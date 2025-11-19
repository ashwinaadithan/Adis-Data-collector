"""
Pydantic validation helpers and data canonicalization
"""
from typing import Any, Dict, List, Type
from pydantic import BaseModel, ValidationError
from utils.logger import get_logger

logger = get_logger(__name__)


def validate_model(
    model_class: Type[BaseModel],
    data: Dict[str, Any],
) -> BaseModel | None:
    """
    Validate data against Pydantic model
    
    Returns:
        Validated model instance or None if validation fails
    """
    
    try:
        return model_class(**data)
    except ValidationError as e:
        logger.warning(
            "validation_failed",
            model=model_class.__name__,
            errors=e.errors(),
        )
        return None


def validate_many(
    model_class: Type[BaseModel],
    data_list: List[Dict[str, Any]],
) -> List[BaseModel]:
    """
    Validate list of data against Pydantic model
    
    Returns:
        List of validated model instances (invalid items filtered out)
    """
    
    validated = []
    for item in data_list:
        validated_item = validate_model(model_class, item)
        if validated_item:
            validated.append(validated_item)
    
    return validated


def canonicalize_fields(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Canonicalize field names and values
    - Lowercase field names
    - Strip whitespace
    - Normalize common variations
    """
    
    canonical = {}
    
    for key, value in data.items():
        # Normalize key
        canonical_key = key.lower().strip().replace(" ", "_")
        
        # Normalize value
        if isinstance(value, str):
            canonical_value = value.strip()
        else:
            canonical_value = value
        
        canonical[canonical_key] = canonical_value
    
    return canonical


def merge_records(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Merge multiple records into single record
    Takes most common value for each field
    """
    
    from collections import Counter
    
    if not records:
        return {}
    
    if len(records) == 1:
        return records[0]
    
    merged = {}
    all_keys = set()
    for record in records:
        all_keys.update(record.keys())
    
    for key in all_keys:
        values = [r.get(key) for r in records if key in r]
        
        # Take most common value
        if values:
            counter = Counter(str(v) for v in values)
            most_common = counter.most_common(1)[0][0]
            
            # Convert back to original type if possible
            for v in values:
                if str(v) == most_common:
                    merged[key] = v
                    break
    
    return merged