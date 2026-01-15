from rdkit import Chem
from rdkit.Chem import Descriptors, Crippen, QED, SanitizeMol, SanitizeFlags
from rdkit.Chem.rdMolDescriptors import CalcTPSA, CalcNumHBD, CalcNumHBA, CalcNumRotatableBonds
from typing import Optional, Dict, Any


class ChemistryToolkit:
    """Chemistry tooling using RDKit for validation and property calculation"""
    
    @staticmethod
    def validate_and_sanitize(smiles: str) -> Optional[Chem.Mol]:
        """Validate and sanitize SMILES string"""
        try:
            mol = Chem.MolFromSmiles(smiles)
            if mol is None:
                return None
            
            try:
                SanitizeMol(mol, sanitizeOps=SanitizeFlags.SANITIZE_ALL)
            except:
                return None
            
            return mol
        except:
            return None
    
    @staticmethod
    def compute_properties(mol: Chem.Mol) -> Dict[str, Any]:
        """Compute all core descriptors for a molecule"""
        return {
            "molecular_weight": Descriptors.MolWt(mol),
            "logp": Crippen.MolLogP(mol),
            "hbd": CalcNumHBD(mol),
            "hba": CalcNumHBA(mol),
            "tpsa": CalcTPSA(mol),
            "rotatable_bonds": CalcNumRotatableBonds(mol),
            "qed": QED.qed(mol)
        }

