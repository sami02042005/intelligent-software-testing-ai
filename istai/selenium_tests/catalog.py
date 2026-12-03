"""Catalogue des scénarios automatisés.

Chaque cas de test porte un automation_id stable. Ce module fait le lien
entre cet identifiant et le nœud pytest réel pour chaque suite.
Aucun résultat n'est simulé : seuls les nœuds existants sont exécutés.
"""
from __future__ import annotations

FUNCTIONAL = "istai/selenium_tests/suites/functional"
CROSS = "istai/selenium_tests/suites/cross_browser/test_cross_browser.py"
RESPONSIVE = "istai/selenium_tests/suites/responsive/test_responsive.py"
PERFORMANCE = "istai/selenium_tests/suites/performance/test_performance.py"

# automation_id -> {suite: node pytest}
CATALOG: dict[str, dict[str, str]] = {
    "US01_REGISTER_VALID": {
        "functional": f"{FUNCTIONAL}/test_us01_registration.py::test_us01_register_valid",
        "cross_browser": f"{CROSS}::test_cross_us01_register",
        "responsive": f"{RESPONSIVE}::test_responsive_us01_register",
    },
    "US01_INVALID_EMAIL": {
        "functional": f"{FUNCTIONAL}/test_us01_registration.py::test_us01_invalid_email",
    },
    "US01_SHORT_PASSWORD": {
        "functional": f"{FUNCTIONAL}/test_us01_registration.py::test_us01_short_password",
    },
    "US01_DUPLICATE_EMAIL": {
        "functional": f"{FUNCTIONAL}/test_us01_registration.py::test_us01_duplicate_email",
    },
    "US01_EMPTY_FIELDS": {
        "functional": f"{FUNCTIONAL}/test_us01_registration.py::test_us01_empty_fields",
    },
    "US02_LOGIN_VALID": {
        "functional": f"{FUNCTIONAL}/test_us02_authentication.py::test_us02_login_valid",
        "cross_browser": f"{CROSS}::test_cross_us02_login",
        "responsive": f"{RESPONSIVE}::test_responsive_us02_login",
        "performance": f"{PERFORMANCE}::test_perf_us02_login",
    },
    "US02_WRONG_PASSWORD": {
        "functional": f"{FUNCTIONAL}/test_us02_authentication.py::test_us02_wrong_password",
    },
    "US02_UNKNOWN_USER": {
        "functional": f"{FUNCTIONAL}/test_us02_authentication.py::test_us02_unknown_user",
    },
    "US02_EMPTY_FIELDS": {
        "functional": f"{FUNCTIONAL}/test_us02_authentication.py::test_us02_empty_fields",
    },
    "US02_LOGOUT": {
        "functional": f"{FUNCTIONAL}/test_us02_authentication.py::test_us02_logout",
    },
    "US03_ADD_VALID": {
        "functional": f"{FUNCTIONAL}/test_us03_add_task.py::test_us03_add_valid",
        "cross_browser": f"{CROSS}::test_cross_us03_add_task",
        "responsive": f"{RESPONSIVE}::test_responsive_us03_add_task",
        "performance": f"{PERFORMANCE}::test_perf_us03_add_task",
    },
    "US03_EMPTY_TITLE": {
        "functional": f"{FUNCTIONAL}/test_us03_add_task.py::test_us03_empty_title",
    },
    "US03_TITLE_TOO_LONG": {
        "functional": f"{FUNCTIONAL}/test_us03_add_task.py::test_us03_title_too_long",
    },
    "US03_PAST_DUE_DATE": {
        "functional": f"{FUNCTIONAL}/test_us03_add_task.py::test_us03_past_due_date",
    },
    "US03_SPECIAL_CHARS": {
        "functional": f"{FUNCTIONAL}/test_us03_add_task.py::test_us03_special_chars",
    },
    "US04_EDIT_TITLE": {
        "functional": f"{FUNCTIONAL}/test_us04_edit_task.py::test_us04_edit_title",
        "performance": f"{PERFORMANCE}::test_perf_us04_edit_task",
    },
    "US04_EDIT_EMPTY_TITLE": {
        "functional": f"{FUNCTIONAL}/test_us04_edit_task.py::test_us04_edit_empty_title",
    },
    "US04_EDIT_CANCEL": {
        "functional": f"{FUNCTIONAL}/test_us04_edit_task.py::test_us04_edit_cancel",
    },
    "US04_EDIT_OTHER_USER": {
        "functional": f"{FUNCTIONAL}/test_us04_edit_task.py::test_us04_edit_other_user",
    },
    "US04_EDIT_TITLE_LIMIT": {
        "functional": f"{FUNCTIONAL}/test_us04_edit_task.py::test_us04_edit_title_limit",
    },
    "US05_DELETE_TASK": {
        "functional": f"{FUNCTIONAL}/test_us05_delete_task.py::test_us05_delete_task",
        "cross_browser": f"{CROSS}::test_cross_us05_delete_task",
    },
    "US05_DELETE_CANCEL": {
        "functional": f"{FUNCTIONAL}/test_us05_delete_task.py::test_us05_delete_cancel",
    },
    "US05_DELETE_OTHER_USER": {
        "functional": f"{FUNCTIONAL}/test_us05_delete_task.py::test_us05_delete_other_user",
    },
    "US05_DELETE_PERSISTENCE": {
        "functional": f"{FUNCTIONAL}/test_us05_delete_task.py::test_us05_delete_persistence",
    },
    "US05_DELETE_UNKNOWN_ID": {
        "functional": f"{FUNCTIONAL}/test_us05_delete_task.py::test_us05_delete_unknown_id",
    },
    "US06_SEARCH_EXACT": {
        "functional": f"{FUNCTIONAL}/test_us06_search_state.py::test_us06_search_exact",
        "cross_browser": f"{CROSS}::test_cross_us06_search",
        "responsive": f"{RESPONSIVE}::test_responsive_us06_search",
        "performance": f"{PERFORMANCE}::test_perf_us06_search",
    },
    "US06_SEARCH_PARTIAL": {
        "functional": f"{FUNCTIONAL}/test_us06_search_state.py::test_us06_search_partial",
    },
    "US06_SEARCH_NO_RESULT": {
        "functional": f"{FUNCTIONAL}/test_us06_search_state.py::test_us06_search_no_result",
    },
    "US06_TOGGLE_COMPLETE": {
        "functional": f"{FUNCTIONAL}/test_us06_search_state.py::test_us06_toggle_complete",
        "cross_browser": f"{CROSS}::test_cross_us06_toggle",
        "responsive": f"{RESPONSIVE}::test_responsive_us06_toggle",
        "performance": f"{PERFORMANCE}::test_perf_us06_toggle",
    },
    "US06_TOGGLE_REOPEN": {
        "functional": f"{FUNCTIONAL}/test_us06_search_state.py::test_us06_toggle_reopen",
    },
}


def node_for(automation_id: str | None, suite: str) -> str | None:
    if not automation_id:
        return None
    return CATALOG.get(automation_id, {}).get(suite)


def automations_for_suite(suite: str) -> list[str]:
    return [key for key, mapping in CATALOG.items() if suite in mapping]
