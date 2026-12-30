"""Sample content so the app is useful before any API key is added."""

from __future__ import annotations

import sqlite3

from xtz.brand import DEMO_BOT_NAME, DEMO_SITE_NAME, DEFAULT_COLOR, DEFAULT_GREETING, NAME
from xtz.db import get_meta, set_meta
from xtz.ingest import add_source

DEMO_SOURCES = [
    {
        "title": "Harborlight Books — About",
        "origin": "demo://harborlight/about",
        "text": """
Harborlight Books is an independent bookshop on the harbour in Port Ellison.
The shop sells new fiction, poetry, children's books, and a small selection of local history titles.
Harborlight Books is owned and run by the shop team. It is not a chain.

The shop is at 18 Quay Street, Port Ellison. The nearest car park is Harbour Lot B, two minutes on foot.
Step-free access is available from the quay-side entrance. A lift serves the upstairs reading room.
""",
    },
    {
        "title": "Harborlight Books — Hours",
        "origin": "demo://harborlight/hours",
        "text": """
Opening hours: Harborlight Books is open Tuesday to Saturday from 10:00 to 18:00, and Sunday from 11:00 to 16:00.
The shop is closed on Mondays and on 25 December, 26 December, and 1 January.

The upstairs reading room follows the same hours as the shop. Last entry to the reading room is 30 minutes before closing.
""",
    },
    {
        "title": "Harborlight Books — Orders and shipping",
        "origin": "demo://harborlight/shipping",
        "text": """
Customers can order by email at orders@harborlight.example or in the shop.
Orders placed before 14:00 on a working day are packed the same day.

Standard shipping within the country takes 3 to 5 working days and costs 4.50.
Express shipping takes 1 to 2 working days and costs 9.00.
Orders over 40.00 ship free with standard shipping.
Harborlight Books does not ship internationally.

Click and collect is free. Collect orders are held for 7 days.
""",
    },
    {
        "title": "Harborlight Books — Returns and membership",
        "origin": "demo://harborlight/returns",
        "text": """
Unused books in saleable condition can be returned within 30 days with a receipt.
Sale books and gift cards cannot be returned.
Refunds go back to the original payment method within 5 working days of the return arriving.

The Harborlight membership costs 25 per year. Members get 10 percent off books, invitations to evening readings, and free standard shipping.
Membership does not include café drinks. The shop does not have a café.
""",
    },
    {
        "title": "Harborlight Books — Events",
        "origin": "demo://harborlight/events",
        "text": """
Harborlight Books hosts a free poetry reading on the first Thursday of each month at 19:00.
A children's story hour runs on Saturdays at 10:30. No booking is needed for story hour.
Evening readings need a free ticket from the shop desk or by emailing events@harborlight.example.
The shop can host private reading-room hire on Mondays, when the shop is otherwise closed. Hire enquiries go to events@harborlight.example.
""",
    },
]


def seed_demo(conn: sqlite3.Connection) -> None:
    if get_meta(conn, "demo_seeded") == "1":
        return
    existing = conn.execute("SELECT COUNT(*) AS n FROM sources").fetchone()["n"]
    if existing:
        set_meta(conn, "demo_seeded", "1")
        return
    for source in DEMO_SOURCES:
        add_source(
            conn,
            kind="demo",
            title=source["title"],
            text=source["text"],
            origin=source["origin"],
        )
    set_meta(conn, "demo_seeded", "1")
    if get_meta(conn, "bot_name") in {None, "", NAME}:
        set_meta(conn, "bot_name", DEMO_BOT_NAME)
    if get_meta(conn, "bot_greeting") in {None, "", DEFAULT_GREETING}:
        set_meta(conn, "bot_greeting", f"Hi — ask me about {DEMO_SITE_NAME} hours, orders, or events.")
    if not get_meta(conn, "bot_color"):
        set_meta(conn, "bot_color", DEFAULT_COLOR)
