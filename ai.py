def sort_by_score(items: list[dict]) -> list[dict]:
    """
    Sort a list of dicts by 'score' descending, 
    then by 'name' ascending for ties.
    """
    return sorted(items, key=lambda x: (-x['score'], x['name']))   