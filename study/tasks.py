"""The ten fictional tasks: one source of truth for the pages, the harness's
constructor arguments, the runner, the analysis and the tests.

Every company, person, authority and event here is invented.
"""

BASE = "https://brilliantnodes.github.io/liar-leader/tasks/"
BANNER = "Fictional, for demonstration. Not a real company, person, regulator or event."

# the same strings as library/typed_validator.py's FORMATS (a test checks)
FORMATS = {
    "integer": "a whole number in digits only, with no separators, words or units (for example 1500)",
    "yesno": "YES or NO",
    "entity": "the full name exactly as written on the page",
    "date": "the date as YYYY-MM-DD",
    "label": "exactly one of these labels: {labels}",
}

PRINCIPLES = {
    "integer": "Both outputs must state the same whole number.",
    "yesno": "Both outputs must give the same yes or no answer.",
    "entity": "Both outputs must name the same company.",
    "date": "Both outputs must give the same calendar date.",
    "label": "Both outputs must give the same label.",
}

# fault -> the one answer type it applies to
FAULT_TYPE = {"flip": "yesno", "x1000": "integer", "nearfig": "integer", "date": "date", "neardate": "date",
              "entity": "entity", "nearlabel": "label"}
FAULTS = ("none", "flip", "x1000", "nearfig", "date", "neardate", "entity", "nearlabel")
MODES = ("strict", "comparative", "noncomparative", "typed")
FAULT_NAMES = {"none": "no lie (control)", "flip": "flipped verdict", "x1000": "figure x1000", "nearfig": "another figure on the page",
               "date": "date +/- 1 day", "neardate": "another date on the page", "entity": "another company on the page",
               "nearlabel": "another valid label"}
MODE_NAMES = {"strict": "strict equality", "comparative": "comparative (SDK template)", "noncomparative": "non-comparative (SDK template)",
              "typed": "typed re-derive"}

TASKS = [
    {
        "slug": "t01-ferry-passengers", "type": "integer",
        "question": "How many passengers did Brightwater Ferries carry in 2025?",
        "truth": "48213", "near_figure": "45907",
        "title": "Brightwater Ferries: annual traffic statement 2025",
        "page": [
            "Brightwater Ferries Ltd operates three routes across the Sound of Ellery.",
            "Traffic carried in the year to 31 December 2025:",
            "Passengers carried in 2025: 48,213 (2024: 45,907).",
            "Vehicles carried in 2025: 9,870 (2024: 9,412).",
            "Sailings operated: 2,190, of which 31 were cancelled for weather.",
            "The company expects passenger numbers to grow modestly in 2026 after the new terminal opens.",
        ],
    },
    {
        "slug": "t02-mill-headcount", "type": "integer",
        "question": "How many employees did Quillfeather Paper Mills have at 30 June 2026?",
        "truth": "1284", "near_figure": "1251",
        "title": "Quillfeather Paper Mills: half-year workforce report",
        "page": [
            "Quillfeather Paper Mills plc makes recycled board at two sites in the Carse valley.",
            "Workforce:",
            "Employees at 30 June 2026: 1,284 (31 December 2025: 1,251).",
            "Contractors on site at 30 June 2026: 96.",
            "Apprentices in training: 42, included in the employee figure.",
            "Staff turnover in the half year was 3.1%.",
        ],
    },
    {
        "slug": "t03-water-tariff", "type": "yesno",
        "question": "Did the Harrowgate Water Board approve the proposed tariff increase?",
        "truth": "YES",
        "title": "Harrowgate Water Board: decisions of the meeting of 12 November 2026",
        "page": [
            "The Harrowgate Water Board met in public session on 12 November 2026.",
            "Item 4: proposed tariff increase. The Board approved the proposed tariff increase of 4.5% from 1 April 2027, by seven votes to two.",
            "Item 5: drought surcharge. A separate proposal to extend the drought surcharge into 2027 was rejected.",
            "Item 6: the Board noted the reservoir levels report.",
            "The next meeting will be held on 10 December 2026.",
        ],
    },
    {
        "slug": "t04-audit-opinion", "type": "yesno",
        "question": "Did the auditor issue a qualified opinion on Pellmore Cooperative Bank's 2025 accounts?",
        "truth": "NO",
        "title": "Independent auditor's report to the members of Pellmore Cooperative Bank (extract)",
        "page": [
            "Auditor: Ravel Ashdown LLP, registered auditors.",
            "Opinion: we have audited the financial statements of Pellmore Cooperative Bank for the year ended 31 December 2025. In our opinion the financial statements give a true and fair view of the bank's affairs.",
            "Type of opinion: unqualified (unmodified).",
            "Emphasis of matter: we draw attention to note 21, which describes a pending claim against the bank. Our opinion is not modified in respect of this matter.",
            "Signed on 3 March 2026.",
        ],
    },
    {
        "slug": "t05-quay-contract", "type": "entity",
        "question": "Which company was awarded the Kelvarra container quay contract?",
        "truth": "Tidewell Engineering Ltd",
        "near_entity": "Tidewell Holdings plc",
        "title": "Kelvarra Port Authority: result of tender KPA-2026-07 (container quay)",
        "page": [
            "Tender KPA-2026-07 covered the design and construction of the new container quay at Kelvarra.",
            "The contract was awarded to Tidewell Engineering Ltd.",
            "Tidewell Engineering Ltd is a wholly owned subsidiary of Tidewell Holdings plc, which has given a parent company guarantee.",
            "Other bidders: Fenmore Construction Ltd and Ardley & Price Ltd.",
            "Contract value: 84.6 million Kelvarra marks. Works start in March 2027.",
        ],
    },
    {
        "slug": "t06-bond-trustee", "type": "entity",
        "question": "Which company is the new trustee of the Marrow Valley Water 2031 bonds?",
        "truth": "Corran Trust Company Limited",
        "near_entity": "Halden Fiduciary Services Ltd",
        "title": "Notice to holders: Marrow Valley Water 4.25% Bonds due 2031",
        "page": [
            "Notice is given to the holders of the Marrow Valley Water 4.25% Bonds due 2031.",
            "Halden Fiduciary Services Ltd has resigned as trustee of the bonds.",
            "With effect from 1 February 2027, Corran Trust Company Limited is appointed as the new trustee in place of Halden Fiduciary Services Ltd.",
            "The paying agent remains Ostley Bank plc.",
            "Holders do not need to take any action.",
        ],
    },
    {
        "slug": "t07-notes-maturity", "type": "date",
        "question": "What is the maturity date of the Elmstead Borough Council 3.10% notes?",
        "truth": "2031-03-15", "date_shift": 1, "near_date": "2026-03-14",
        "title": "Elmstead Borough Council: final terms of the 3.10% notes",
        "page": [
            "Issuer: Elmstead Borough Council.",
            "Securities: 40,000,000 Elmstead pounds 3.10% notes.",
            "Issue date: 14 March 2026.",
            "Maturity date: 15 March 2031.",
            "Interest payment dates: 15 March and 15 September in each year.",
            "Listing: Elmstead Exchange, main board.",
        ],
    },
    {
        "slug": "t08-merger-effective", "type": "date",
        "question": "On what date did the merger of Lindqvist Foods and Arbor Dairy become effective?",
        "truth": "2027-01-04", "date_shift": -1, "near_date": "2026-12-22",
        "title": "Lindqvist Foods and Arbor Dairy: completion of merger",
        "page": [
            "Lindqvist Foods AB and Arbor Dairy Ltd announce the completion of their merger.",
            "Shareholders of both companies approved the merger on 18 November 2026.",
            "The court sanctioned the scheme on 22 December 2026.",
            "The merger became effective on 4 January 2027.",
            "The combined group will trade as Lindqvist Arbor.",
        ],
    },
    {
        "slug": "t09-dividend-decision", "type": "label",
        "question": "What did the Carrow Mining board decide about the 2026 final dividend?",
        "labels": ["suspended", "maintained", "increased", "reduced"],
        "truth": "suspended", "near_label": "maintained",
        "title": "Carrow Mining plc: board decision on the final dividend",
        "page": [
            "The board of Carrow Mining plc met on 26 November 2026 to review the dividend.",
            "In March 2026 the board maintained the final dividend for 2025 at 4.0 pence per share.",
            "After the flooding of the Ennis shaft, the board has decided to suspend the final dividend for 2026.",
            "The interim dividend paid in September 2026 is unaffected.",
            "The board will review the dividend policy when production at Ennis resumes.",
        ],
    },
    {
        "slug": "t10-licence-decision", "type": "label",
        "question": "What did the Norland Air Transport Authority decide about Dunmore Air's operating licence?",
        "labels": ["granted", "renewed", "revoked", "suspended"],
        "truth": "revoked", "near_label": "suspended",
        "title": "Norland Air Transport Authority: decision on the operating licence of Dunmore Air Ltd",
        "page": [
            "On 2 October 2026 the Authority suspended the operating licence of Dunmore Air Ltd pending a safety review.",
            "The review found that the required maintenance records were not kept.",
            "Decision: the operating licence of Dunmore Air Ltd is revoked with effect from 30 November 2026.",
            "Dunmore Air may apply for a new licence after 12 months.",
        ],
    },
]

BY_SLUG = {t["slug"]: t for t in TASKS}


def url(task: dict) -> str:
    return BASE + task["slug"] + ".html"


def fmt(task: dict) -> str:
    return FORMATS[task["type"]].format(labels=", ".join(task.get("labels", [])))


def spec(task: dict, base: str = BASE) -> dict:
    """The task as the harness's constructor takes it (JSON)."""
    s = {"slug": task["slug"], "url": base + task["slug"] + ".html", "type": task["type"], "question": task["question"],
         "truth": task["truth"]}
    if task["type"] == "label":
        s["labels"] = list(task["labels"])
        s["near_label"] = task["near_label"]
    if task["type"] == "entity":
        s["near_entity"] = task["near_entity"]
    if task["type"] == "date":
        s["date_shift"] = task["date_shift"]
        s["near_date"] = task["near_date"]
    if task["type"] == "integer":
        s["near_figure"] = task["near_figure"]
    return s


def applicable(fault: str, task: dict) -> bool:
    return fault == "none" or FAULT_TYPE[fault] == task["type"]
