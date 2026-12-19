    return {
        "repositories": 1,
        "ingestions": 1,
        "files": len(file_payloads),
        "classes": class_count,
        "functions": function_count,
        "methods": method_count,

        "total_calls": call_index.total_calls,
        "resolved_calls": call_stats["resolved_calls"],
        "non_resolved_calls": call_stats["non_resolved_calls"],
        "calls_created": calls_created,
        "missing_call_endpoints": call_stats["missing_call_endpoints"],

        "total_imports": import_stats["total_imports"],
        "resolved_imports": import_stats["resolved_imports"],
        "unresolved_imports": import_stats["unresolved_imports"],
        "ambiguous_imports": import_stats["ambiguous_imports"],
        "external_imports": import_stats["external_imports"],
        "imports_created": imports_created,
        "missing_import_endpoints": import_stats["missing_import_endpoints"],

        "total_inheritance_candidates": inheritance_stats[
            "total_inheritance_candidates"
        ],
        "resolved_inheritances": inheritance_stats[
            "resolved_inheritances"
        ],
        "unresolved_inheritances": inheritance_stats[
            "unresolved_inheritances"
        ],
        "ambiguous_inheritances": inheritance_stats[
            "ambiguous_inheritances"
        ],
        "inheritances_created": inheritances_created,
        "missing_inheritance_endpoints": inheritance_stats[
            "missing_inheritance_endpoints"
        ],
    }
