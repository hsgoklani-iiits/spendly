from datetime import datetime

from database.db import get_db


def _initials(name):
    words = name.split()
    if not words:
        return "?"
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][0] + words[1][0]).upper()


def _member_since(created_at):
    try:
        return datetime.strptime(created_at, "%Y-%m-%d %H:%M:%S").strftime("%B %Y")
    except (TypeError, ValueError):
        return ""


def get_user_by_id(user_id):
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT id, name, email, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        return None
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "initials": _initials(row["name"]),
        "member_since": _member_since(row["created_at"]),
    }


def get_summary_stats(user_id, date_from=None, date_to=None):
    params = {"user_id": user_id, "date_from": date_from, "date_to": date_to}
    conn = get_db()
    try:
        totals = conn.execute(
            "SELECT COALESCE(SUM(amount), 0), COUNT(*) FROM expenses "
            "WHERE user_id = :user_id "
            "AND (:date_from IS NULL OR date >= :date_from) "
            "AND (:date_to IS NULL OR date <= :date_to)",
            params,
        ).fetchone()
        top = conn.execute(
            "SELECT category FROM expenses WHERE user_id = :user_id "
            "AND (:date_from IS NULL OR date >= :date_from) "
            "AND (:date_to IS NULL OR date <= :date_to) "
            "GROUP BY category ORDER BY SUM(amount) DESC, category ASC LIMIT 1",
            params,
        ).fetchone()
    finally:
        conn.close()
    return {
        "total_spent": round(float(totals[0]), 2),
        "transaction_count": totals[1],
        "top_category": top["category"] if top else "—",
    }
