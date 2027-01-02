"""Summary metrics exclude report excerpts, source filenames and reviewer notes."""
from datetime import datetime, timezone, timedelta
from sqlalchemy import text

# Count each rule once. An earlier follow-up remains in historical totals even
# after a reviewer closes it. Routine matches never count by status alone.
COUNTS = """
WITH decisions AS (
    SELECT DISTINCT ON (review_id, rule_id) review_id, rule_id, decision,
           bool_or(decision='FOLLOW_UP') OVER (PARTITION BY review_id, rule_id) AS flagged
    FROM finding_decisions ORDER BY review_id, rule_id, id DESC
), items AS (
    SELECT r.id, r.document_type, r.created_at, r.status, d.decision,
           CASE WHEN f->>'rule_id' LIKE 'SCI-%' THEN 'scientific'
                WHEN f->>'status' = 'NOT_VERIFIABLE' OR f->>'validation' IN
                    ('NO_SOURCE_MATCH','NO_TEXT_MATCH','CHECK_VALUE') THEN 'evidence'
                WHEN d.flagged THEN 'follow_up' END AS category
    FROM reviews r
    LEFT JOIN LATERAL json_array_elements(r.findings) f ON TRUE
    LEFT JOIN decisions d ON d.review_id=r.id AND d.rule_id=f->>'rule_id'
), counts AS (
    SELECT id, document_type, created_at, status,
        count(category) AS total,
        count(category) FILTER (WHERE decision IS NULL OR decision='FOLLOW_UP') AS pending,
        count(*) FILTER (WHERE category='scientific') AS scientific,
        count(*) FILTER (WHERE category='evidence') AS evidence,
        count(*) FILTER (WHERE category='follow_up') AS follow_up
    FROM items GROUP BY id, document_type, created_at, status
)
"""


def dashboard(db, days):
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=days-1)
    trend = {str(start+timedelta(days=i)): {"total":0,"pending":0} for i in range(days)}
    rows = db.execute(text(COUNTS + """
        SELECT document_type, (created_at AT TIME ZONE 'UTC')::date AS day, count(*) AS documents,
               sum(total) AS total, sum(pending) AS pending, sum(scientific) AS scientific,
               sum(evidence) AS evidence, sum(follow_up) AS follow_up
        FROM counts GROUP BY day, document_type
    """)).mappings()
    result = dict(documents=0, total=0, pending=0, scientific=0, evidence=0, follow_up=0)
    breakdown = {}
    for row in rows:
        for key in result:
            result[key] += int(row[key])
        group = breakdown.setdefault(row["document_type"], {"total":0, "pending":0})
        for metric in ("total", "pending"):
            group[metric] += int(row[metric])
            if str(row["day"]) in trend:
                trend[str(row["day"])][metric] += int(row[metric])
    return {**result, "breakdown":breakdown, "trend":[{"date":day, **v} for day,v in trend.items()]}


def activity(db, pending, offset):
    rows = db.execute(text(COUNTS + """
        SELECT id, document_type, created_at, status, total, pending FROM counts
        WHERE NOT :only_open OR pending > 0
        ORDER BY created_at DESC, id DESC LIMIT 9 OFFSET :skip
    """), {"only_open":pending, "skip":offset}).mappings().all()
    return {"reviews":[dict(row) for row in rows[:8]], "more":len(rows)>8}
