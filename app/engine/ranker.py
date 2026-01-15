from typing import List, Dict, Union, Tuple, Any
from sqlalchemy.orm import Session
import uuid
import logging
from app.core.chemistry import ChemistryToolkit
from app.core.redis_client import JobStateService
from app.core.config import settings
from app.models.job import Job
from app.models.molecule import Molecule
from app.models.trace import Trace

logger = logging.getLogger(__name__)


class RankerAgent:
    """Ranker Agent: Screening, Ranking, and Top-K Selection"""
    
    def __init__(self, db: Session):
        self.db = db
        self.chemistry = ChemistryToolkit()
    
    def _check_uniqueness(self, job_id: Union[uuid.UUID, str], smiles: str, exclude_molecule_id: int = None) -> bool:
        """Check if SMILES is unique in this job"""
        query = self.db.query(Molecule).filter(
            Molecule.job_id == job_id,
            Molecule.smiles == smiles
        )
        if exclude_molecule_id:
            query = query.filter(Molecule.id != exclude_molecule_id)
        existing = query.first()
        return existing is None
    
    def _apply_lipinski_filter(
        self, 
        mw: float, 
        logp: float, 
        hbd: int, 
        hba: int, 
        tpsa: float
    ) -> Tuple[int, bool]:
        """Apply Lipinski + TPSA filter, return (violations, passes)"""
        violations = 0
        
        if mw > settings.lipinski_mw_max:
            violations += 1
        if logp > settings.lipinski_logp_max:
            violations += 1
        if hbd > settings.lipinski_hbd_max:
            violations += 1
        if hba > settings.lipinski_hba_max:
            violations += 1
        if tpsa > settings.tpsa_max:
            violations += 1
        
        passes = violations <= settings.max_lipinski_violations
        return violations, passes
    
    def rank_molecules(self, job_id: Union[uuid.UUID, str], round_number: int) -> Dict[str, any]:
        """Screening + Ranking: Validate, compute properties, filter, and rank"""
        try:
            molecules = self.db.query(Molecule).filter(
                Molecule.job_id == job_id,
                Molecule.round_number == round_number,
                Molecule.molecular_weight.is_(None)
            ).all()
            
            if not molecules:
                return {
                    "molecules_ranked": 0,
                    "valid_molecules": 0,
                    "invalid_molecules": 0,
                    "unique_molecules": 0,
                    "filtered_molecules": 0
                }
            
            valid_count = 0
            invalid_count = 0
            unique_count = 0
            filtered_count = 0
            
            for molecule in molecules:
                try:
                    # Step 1: Validate and sanitize SMILES
                    mol = self.chemistry.validate_and_sanitize(molecule.smiles)
                    
                    if mol is None:
                        logger.warning(f"Invalid SMILES for molecule {molecule.id}: {molecule.smiles}")
                        molecule.is_valid = False
                        invalid_count += 1
                        continue
                    
                    # Step 2: Check uniqueness (exclude current molecule)
                    is_unique = self._check_uniqueness(job_id, molecule.smiles, exclude_molecule_id=molecule.id)
                    molecule.is_unique = is_unique
                    
                    if not is_unique:
                        logger.warning(f"Duplicate SMILES for molecule {molecule.id}: {molecule.smiles}")
                        molecule.is_valid = False
                        invalid_count += 1
                        continue
                    
                    # Step 3: Compute all core descriptors
                    properties = self.chemistry.compute_properties(mol)
                    molecule.molecular_weight = properties["molecular_weight"]
                    molecule.logp = properties["logp"]
                    molecule.hbd = properties["hbd"]
                    molecule.hba = properties["hba"]
                    molecule.tpsa = properties["tpsa"]
                    molecule.rotatable_bonds = properties["rotatable_bonds"]
                    molecule.qed = properties["qed"]
                    
                    # Step 4: Apply Lipinski + TPSA filter
                    violations, passes = self._apply_lipinski_filter(
                        molecule.molecular_weight,
                        molecule.logp,
                        molecule.hbd,
                        molecule.hba,
                        molecule.tpsa
                    )
                    molecule.lipinski_violations = violations
                    molecule.passes_filter = passes
                    
                    # Step 5: Score and rank (QED - penalty * violations)
                    molecule.score = molecule.qed - (settings.violation_penalty * violations)
                    molecule.score = max(0.0, molecule.score)
                    
                    molecule.is_valid = True
                    valid_count += 1
                    unique_count += 1
                    
                    if passes:
                        filtered_count += 1
                    
                except Exception as e:
                    logger.error(f"Error processing molecule {molecule.id} (SMILES: {molecule.smiles}): {e}", exc_info=True)
                    molecule.is_valid = False
                    invalid_count += 1
                    continue
            
            self.db.commit()
            
            # Create trace
            trace = Trace(
                job_id=job_id,
                agent_name="ranker",
                round_number=round_number,
                action="rank_molecules",
                input_data={
                    "round_number": round_number,
                    "total_molecules": len(molecules)
                },
                output_data={
                    "valid_molecules": valid_count,
                    "invalid_molecules": invalid_count,
                    "unique_molecules": unique_count,
                    "filtered_molecules": filtered_count,
                    "molecules_ranked": len(molecules)
                },
                status="SUCCESS"
            )
            self.db.add(trace)
            self.db.commit()
            
            # Update progress
            JobStateService.set_progress(
                job_id,
                {
                    "last_action": "ranker",
                    "last_round": round_number,
                    "molecules_ranked_round": len(molecules),
                    "valid_molecules_round": valid_count,
                    "unique_molecules_round": unique_count,
                    "filtered_molecules_round": filtered_count,
                    "current_step": f"Round {round_number}: Ranked {len(molecules)} molecules ({valid_count} valid, {filtered_count} passed filter)"
                }
            )
            
            return {
                "molecules_ranked": len(molecules),
                "valid_molecules": valid_count,
                "invalid_molecules": invalid_count,
                "unique_molecules": unique_count,
                "filtered_molecules": filtered_count
            }
            
        except Exception as e:
            # Log error
            trace = Trace(
                job_id=job_id,
                agent_name="ranker",
                round_number=round_number,
                action="rank_molecules",
                input_data={"round_number": round_number},
                output_data=None,
                status="ERROR",
                error_message=str(e)
            )
            self.db.add(trace)
            self.db.commit()
            raise
    
    def get_top_k_candidates(
        self, 
        job_id: Union[uuid.UUID, str], 
        top_k: int = 10
    ) -> List[Molecule]:
        """Select and output top_k candidates that passed filter"""
        molecules = self.db.query(Molecule).filter(
            Molecule.job_id == job_id,
            Molecule.is_valid == True,
            Molecule.passes_filter == True,
            Molecule.score.isnot(None)
        ).order_by(Molecule.score.desc()).limit(top_k).all()
        
        return molecules
    
    def prepare_export(self, job_id: Union[uuid.UUID, str], top_k: int = 10) -> Dict[str, Any]:
        """Prepare export data for top_k candidates"""
        top_molecules = self.get_top_k_candidates(job_id, top_k)
        
        return {
            "job_id": str(job_id),
            "top_k": top_k,
            "molecules": [
                {
                    "id": m.id,
                    "smiles": m.smiles,
                    "round_number": m.round_number,
                    "molecular_weight": m.molecular_weight,
                    "logp": m.logp,
                    "hbd": m.hbd,
                    "hba": m.hba,
                    "tpsa": m.tpsa,
                    "rotatable_bonds": m.rotatable_bonds,
                    "qed": m.qed,
                    "lipinski_violations": m.lipinski_violations,
                    "score": m.score
                }
                for m in top_molecules
            ]
        }

