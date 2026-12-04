"""YouTube channels whose latest videos Discover matches against interests (ADR-008).

Each id was checked on 2026-12-04: its public feed
(https://www.youtube.com/feeds/videos.xml?channel_id=...) returned 200 with this title.
Education-first; no entertainment channels. Add a channel only after the same check.
"""

CHANNELS: dict[str, str] = {
    # Math, computer science, machine learning
    "UCYO_jab_esuFRV4b17AJtAw": "3Blue1Brown",
    "UCtYLUTtgS3k1Fg4y5tAhLbw": "StatQuest with Josh Starmer",
    "UCbfYPyITQ-7l4upoX8nvctg": "Two Minute Papers",
    "UC9-y-6csu5WGm29I7JiwpnA": "Computerphile",
    "UCXUPKJO5MZQN11PqgIvyuvQ": "Andrej Karpathy",
    "UCZHmQk67mSJgfCCTn7xBfew": "Yannic Kilcher",
    "UCoxcjq-8xIDTYp3uz647V5A": "Numberphile",
    "UCvjgXvBlbQiydffZU7m1_aw": "The Coding Train",
    "UC8butISFwT-Wl7EV0hUK0BQ": "freeCodeCamp.org",
    "UCCezIgC97PvUuR4_gbFUs5g": "Corey Schafer",
    "UCsBjURrPoezykLs9EqgamOA": "Fireship",
    # Science
    "UCHnyfMqiRRG1u-2MsSQLbXA": "Veritasium",
    "UCsXVk37bltHxD1rDPwtNM8Q": "Kurzgesagt – In a Nutshell",
    "UCUHW94eEFW7hkUMVaZz4eDg": "minutephysics",
    "UC7_gcs09iThXybpVgjHZ_7g": "PBS Space Time",
    "UCEIwxahdLz7bap-VDs9h35A": "Steve Mould",
    "UCFhXFikryT4aFcLkLw2LBLA": "NileRed",
    "UCYeF244yNGuFefuFKqxIAXw": "The Royal Institution",
    "UCBa659QWEk1AI4Tg--mrJ2A": "Tom Scott",
    # General education
    "UCAuUUnT6oDeKwE6v1NGQxug": "TED",
    "UCsooa4yRKGN_zEE8iknghZA": "TED-Ed",
    "UCX6b17PVsYBQ0ip5gyeme-Q": "CrashCourse",
    "UC4a-Gbdw7vOaccHmFo40b9g": "Khan Academy",
    "UCEBb1b_L6zDS3xTUrIALZOw": "MIT OpenCourseWare",
    "UCLXo7UDZvByw2ixzpQCufnA": "Vox",
    # Finance and economics
    "UCASM0cgfkJxQ1ICmRilfHLw": "Patrick Boyle",
    "UCDXTQ8nWmx_EhZ2v-kp7QxA": "Ben Felix",
    "UCFCEuCsyWP0YkP3CZ3Mr01Q": "The Plain Bagel",
    "UCZ4AMrDcNrfy3X6nsU8-rPg": "Economics Explained",
    # Technology, startups, ideas
    "UCcefcZRL2oaA_uBNeo5UOWg": "Y Combinator",
    "UC4QZ_LsYcvcq7qOsOhpAX4A": "ColdFusion",
    "UCddiUEpeqJcYeBxX1IVBKvQ": "The Verge",
    "UCSHZKyawb77ixDdsGog4iWA": "Lex Fridman",
}
