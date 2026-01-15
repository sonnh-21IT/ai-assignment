from typing import List, Union
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
import uuid
from app.core.llm_client import llm_client
from app.core.redis_client import JobStateService
from app.models.job import Job
from app.models.molecule import Molecule
from app.models.trace import Trace


class MoleculeList(BaseModel):
    """Schema for LLM output"""
    smiles: List[str] = Field(
        ..., 
        description="List of valid SMILES strings. Each SMILES must be a string representing a chemical molecular structure."
    )


class GeneratorAgent:
    """Generator Agent uses LLM to generate SMILES strings"""
    
    def __init__(self, db: Session):
        self.db = db
    
    def generate_molecules(
        self, 
        job_id: Union[uuid.UUID, str], 
        request: str, 
        round_number: int,
        seed_smiles: List[str] = None,
        candidates_per_round: int = 10
    ) -> List[str]:
        """Propose candidate molecules from seed SMILES"""
        try:
            # Build prompt
            prompt = self._build_prompt(request, round_number, seed_smiles, candidates_per_round)
            
            # Call LLM with Instructor for structured output
            response = llm_client.chat.completions.create(
                model="gpt-4o",
                response_model=MoleculeList,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a chemistry expert. Your task is to generate SMILES strings representing chemical molecules based on the request. Only return valid SMILES."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=0.7,
                max_retries=3
            )
            
            smiles_list = response.smiles
            
            # Save molecules to database
            job = self.db.query(Job).filter(Job.id == job_id).first()
            if not job:
                raise ValueError(f"Job {job_id} not found")
            
            # Check for existing SMILES in this job to avoid duplicates
            existing_smiles = set(
                self.db.query(Molecule.smiles)
                .filter(Molecule.job_id == job_id)
                .all()
            )
            existing_smiles = {s[0] for s in existing_smiles}
            
            # Filter out duplicates and create molecules
            unique_smiles = []
            molecules = []
            for smiles in smiles_list:
                smiles_clean = smiles.strip()
                if smiles_clean not in existing_smiles:
                    unique_smiles.append(smiles_clean)
                    existing_smiles.add(smiles_clean)  # Track in current batch too
                    molecule = Molecule(
                        job_id=job_id,
                        smiles=smiles_clean,
                        round_number=round_number,
                        is_valid=True  # Will be validated by Ranker
                    )
                    molecules.append(molecule)
                    self.db.add(molecule)
            
            try:
                self.db.commit()
            except Exception as e:
                self.db.rollback()
                raise
            
            # Create trace
            trace = Trace(
                job_id=job_id,
                agent_name="generator",
                round_number=round_number,
                action="generate_molecules",
                input_data={
                    "request": request,
                    "round_number": round_number,
                    "seed_smiles_count": len(seed_smiles) if seed_smiles else 0,
                    "candidates_per_round": candidates_per_round
                },
                output_data={
                    "molecules_generated": len(smiles_list),
                    "unique_molecules_saved": len(molecules),
                    "duplicates_filtered": len(smiles_list) - len(molecules),
                    "smiles": unique_smiles if unique_smiles else smiles_list
                },
                status="SUCCESS"
            )
            self.db.add(trace)
            self.db.commit()
            
            # Update progress to Redis
            JobStateService.set_progress(
                job_id,
                {
                    "last_action": "generator",
                    "last_round": round_number,
                    "molecules_generated_round": len(smiles_list),
                    "unique_molecules_saved_round": len(molecules),
                    "current_step": f"Round {round_number}: Generated {len(smiles_list)} molecules ({len(molecules)} unique)"
                }
            )
            
            return unique_smiles if unique_smiles else smiles_list
            
        except Exception as e:
            # Log error
            trace = Trace(
                job_id=job_id,
                agent_name="generator",
                round_number=round_number,
                action="generate_molecules",
                input_data={"request": request, "round_number": round_number},
                output_data=None,
                status="ERROR",
                error_message=str(e)
            )
            self.db.add(trace)
            self.db.commit()
            raise
    
    def _build_prompt(
        self, 
        request: str, 
        round_number: int, 
        seed_smiles: List[str] = None,
        candidates_per_round: int = 10
    ) -> str:
        """Build LLM prompt with seed SMILES"""
        base_prompt = f"""
Request: {request}
Round: {round_number}
Task: Generate {candidates_per_round} SMILES strings representing chemical molecules.
"""
        
        if seed_smiles:
            base_prompt += f"""
Seed molecules (use as inspiration or starting points):
{', '.join(seed_smiles[:5])}

Generate new molecules that are similar but improved or diverse from the seeds.
"""
        else:
            base_prompt += "\nGenerate diverse molecules that match the request.\n"
        
        base_prompt += """
Notes:
- SMILES must be valid and represent real molecular structures
- Return as a list of SMILES strings
- Each SMILES is a unique character string
"""
        return base_prompt

