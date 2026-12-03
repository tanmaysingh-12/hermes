"""Per-account caps that keep one user from growing the database without
bound ("run up my bill"). The database is a metered resource: Neon's free
plan has 0.5 GB of storage and limited compute hours, and paid plans bill
by usage. The values are generous for a personal budget: 10,000
transactions is roughly 80 a month for ten years."""

MAX_TRANSACTIONS_PER_USER = 10_000
MAX_RULES_PER_USER = 50
MAX_IMPORT_ROWS = 1_000          # data rows per CSV upload
MAX_BACKDATE_DAYS = 366          # how far back a recurring rule may start
MAX_FUTURE_DAYS = 5 * 366        # how far ahead a recurring rule may start
