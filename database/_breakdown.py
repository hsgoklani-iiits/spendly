from database._common import slug
from database.db import get_db


def get_category_breakdown(user_id, date_from=None, date_to=None):
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT category, SUM(amount) AS total FROM expenses "
            "WHERE user_id = :user_id "
            "AND (:date_from IS NULL OR date >= :date_from) "
            "AND (:date_to IS NULL OR date <= :date_to) "
            "GROUP BY category "
            "ORDER BY SUM(amount) DESC, category ASC",
            {"user_id": user_id, "date_from": date_from, "date_to": date_to},
        ).fetchall()
    finally:
        conn.close()

    grand_total = sum(row["total"] for row in rows)
    if not rows or grand_total <= 0:
        return []

    breakdown = [
        {
            "name": row["category"],
            "slug": slug(row["category"]),
            "amount": round(float(row["total"]), 2),
            "percent": round(row["total"] / grand_total * 100),
        }
        for row in rows
    ]
    breakdown[0]["percent"] += 100 - sum(item["percent"] for item in breakdown)
    return breakdown
