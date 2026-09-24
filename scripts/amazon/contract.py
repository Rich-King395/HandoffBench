"""Frozen identities and calibrated replay-entry steps for Amazon seed tasks."""

MEAD_TITLE = 'Mead Spiral Notebook, 1 Subject, College Ruled Paper, 7-1/2" x 10-1/2", 70 Sheets per Notebook, Colors Will Vary, 6 Pack (73065)'
TAJA_RESULT_TITLE = 'Taja Lined Spiral Notebook for Work, 5.7"x7.9" Spiral Journal College Ruled'
TAJA_TITLE = TAJA_RESULT_TITLE + ' Green, Journals for Writing, Hardcover Work Notebooks for Note Taking and Office School Supplies, 140 Pages'
TAJA_PINK_TITLE = TAJA_TITLE.replace('Ruled Green,', 'Ruled Pink,')
TAJA_BLACK_TITLE = TAJA_TITLE.replace('Ruled Green,', 'Ruled Black,')
TAJA_COLOR_QUERY = 'Taja notebook'
TAJA_COLOR_RESULT_TITLE = 'Lined Spiral Notebook for Work, 5.7"x7.9" Spiral Journal College Ruled'
TAJA_GREEN_RESULT_SPEC = 'Green, Journals for Writing, Hardcover Work Notebooks for Note Taking and Office School Supplies, 140 Pages'

# Source: API31 / Amazon32.17.0.100 device recordings, 2026-09-21.
# Entry-only preparation; normal initial preparation never sorts a query.
# Category count varies with the live results. Stop as soon as Sort by is
# visible; never assume a single swipe reaches the bottom of the category list.
MAX_SORT_TAB_SCROLLS = 4
# 2062 replay 2 (acceptance-a-v1, 2026-09-22) showed Sort by in the
# screenshot while immediate post-swipe AX omitted it. Parameter sort children
# may observe the same sheet again before issuing another gesture. Three total
# captures per scroll, including the initial capture; the four-scroll cap stays.
MAX_SORT_TAB_OBSERVATIONS = 3
SORT_TAB_OBSERVATION_INTERVAL = 0.35
SORT_ENTRY_ACTIONS = (
    ('amazon_notebook_results', {'op': 'click', 'target': 'amazon_filters_open'}, 'amazon_filters'),
    ('amazon_filters', {'op': 'swipe', 'target': 'amazon_filter_tabs', 'direction': 'up',
                        'percent': 0.85, 'duration_ms': 600}, 'amazon_filters_sort_tab'),
    ('amazon_filters_sort_tab', {'op': 'click', 'target': 'amazon_sort_tab'}, 'amazon_sort_featured'),
    ('amazon_sort_featured', {'op': 'click', 'target': 'amazon_sort_low'}, 'amazon_2055_entry'),
)
