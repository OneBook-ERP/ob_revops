"""The agreed lead, deal and source model, as data.

Setup reads these to create or update records, and the mapping patch reads the
*_MAP tables to move existing data onto them. Change the model here, nowhere else.
"""

# (name, type, color, position). CRM itself defaults new leads to "New" and marks
# converted ones "Qualified" (crm_lead.mark_converted), so both names must stay.
LEAD_STATUSES = [
	("New", "Open", "gray", 1),
	("Attempting Contact", "Open", "blue", 2),
	("Connected", "Ongoing", "orange", 3),
	("Nurture", "On Hold", "amber", 4),
	("Qualified", "Won", "green", 5),
	("Disqualified", "Lost", "red", 6),
]

DEAL_STATUSES = [
	("Meeting to Book", "Open", 10, "gray", 1),
	("Discovery Done", "Open", 20, "blue", 2),
	("Demo / Process Audit", "Ongoing", 30, "pink", 3),
	("Proposal Sent", "Ongoing", 50, "orange", 4),
	("Negotiation", "Ongoing", 70, "amber", 5),
	("Ready to Close", "Ongoing", 90, "yellow", 6),
	("Won", "Won", 100, "green", 7),
	("Stalled", "On Hold", 0, "black", 8),
	("Lost", "Lost", 0, "red", 9),
]

LEAD_LOST_REASONS = [
	"Not ICP",
	"Different Need",
	"Junk / Invalid Contact",
	"Duplicate",
	"Unresponsive",
	"Student / Job Seeker / Vendor Pitch",
]

DEAL_LOST_REASONS = [
	# CRM ships the first six; kept under its names rather than duplicated.
	"Pricing",
	"Competition",
	"Budget Constraints",
	"Missing Features",
	"No Decision-Maker",
	"Long Sales Cycle",
	"Built In-house / Stayed on Excel",
	"Not a Real Opportunity",
	# "Different Need" and "Unresponsive" are shared with leads; CRM ships "Other".
]

COMPETITORS = ["Tally", "Zoho", "Odoo", "SAP Business One", "Busy", "Marg", "Other"]

CHANNEL_GROUPS = [
	"Outbound",
	"Inbound - Organic",
	"Inbound - Paid",
	"Referral",
	"Partner",
	"Events",
	"Existing",
	"Unknown",
]

# (name, channel group, is paid)
SOURCES = [
	("Cold Call", "Outbound", 0),
	("Cold Email (Apollo)", "Outbound", 0),
	("LinkedIn Outreach", "Outbound", 0),
	("ABM", "Outbound", 0),
	("List Import", "Outbound", 0),
	("Website - Search", "Inbound - Organic", 0),
	("Website - Direct", "Inbound - Organic", 0),
	("Website - Unattributed", "Inbound - Organic", 0),
	("YouTube", "Inbound - Organic", 0),
	("Instagram", "Inbound - Organic", 0),
	("LinkedIn Organic", "Inbound - Organic", 0),
	("WhatsApp", "Inbound - Organic", 0),
	("Google Ads", "Inbound - Paid", 1),
	("Meta Ads", "Inbound - Paid", 1),
	("LinkedIn Ads", "Inbound - Paid", 1),
	("YouTube Ads", "Inbound - Paid", 1),
	("Customer Referral", "Referral", 0),
	("Personal Network", "Referral", 0),
	("Customer's Vendor", "Referral", 0),
	("Sales Partner", "Partner", 0),
	("CA / Accountant Partner", "Partner", 0),
	("Frappe Ecosystem", "Partner", 0),
	("Webinar", "Events", 0),
	("Exhibition / Event", "Events", 0),
	("Walk In", "Events", 0),
	("Existing Customer", "Existing", 0),
	("Unattributed", "Unknown", 0),
	# CRM's Facebook lead sync writes this name literally (lead_syncing/facebook.py),
	# so the record has to exist; lead.normalise_source turns it into Meta Ads.
	("Facebook", "Inbound - Paid", 1),
]

# Sources CRM's sync writes under a name of its own: source -> (channel, offer).
# CRM's own forms stamp "Web Form"; one without our campaign is honestly unattributed.
SOURCE_ALIASES = {"Facebook": ("Meta Ads", "Meta Lead Form"), "Web Form": ("Unattributed", "Contact Form")}

# (name, intent the offer signals)
OFFERS = [
	("Demo Request", "Hot"),
	("Free Trial", "Hot"),
	("Process Audit", "Hot"),
	("Migration Assessment", "Hot"),
	("Pricing / Quote", "Hot"),
	("Self Diagnose", "Warm"),
	("Content Download", "Warm"),
	("Webinar Registration", "Warm"),
	("WhatsApp Chat", "Warm"),
	("Contact Form", "Warm"),
	("Meta Lead Form", "Warm"),
]

# Seeded into FCRM Settings once, while the table is empty. Industry-led on
# purpose: atom's no_of_employees is the form default on almost every lead, so a
# size-only rule would grade nearly everything C.
DEFAULT_ICP_RULES = [
	{"icp_fit": "A - Ideal", "industry": "Manufacturing", "employees_from": "11-50", "employees_to": "201-500"},
	{"icp_fit": "A - Ideal", "industry": "Retail & Wholesale", "employees_from": "11-50", "employees_to": "201-500"},
	{"icp_fit": "B - Good", "industry": "Manufacturing"},
	{"icp_fit": "B - Good", "industry": "Retail & Wholesale"},
	{"icp_fit": "B - Good", "industry": "Education"},
]

ICP_FITS = ["A - Ideal", "B - Good", "C - Weak", "X - Not ICP"]
EMPLOYEE_BANDS = ["1-10", "11-50", "51-200", "201-500", "501-1000", "1000+"]

# Old lead status -> (new status, fields to fill where empty). Covers atom's own
# statuses and the ones CRM installs by default.
LEAD_STATUS_MAP = {
	"Open - Do call": ("Attempting Contact", {}),
	"Contacted": ("Connected", {}),
	"High Indent - Nurture": ("Nurture", {"lead_temperature": "Hot"}),
	"Maybe - ICP Less Indent": ("Nurture", {"icp_fit": "C - Weak", "lead_temperature": "Cold"}),
	"Rethink - Different Need": ("Disqualified", {"lost_reason": "Different Need"}),
	"Junk - Don't Touch": ("Disqualified", {"lost_reason": "Junk / Invalid Contact"}),
	"Converted": ("Qualified", {}),
	"Unqualified": ("Disqualified", {"lost_reason": "Not ICP"}),
	"Junk": ("Disqualified", {"lost_reason": "Junk / Invalid Contact"}),
}

DEAL_STATUS_MAP = {
	"Qualified - Get Meeting": ("Meeting to Book", {}),
	"Qualification": ("Meeting to Book", {}),
	"Discovery Call": ("Discovery Done", {}),
	"Demo Call": ("Demo / Process Audit", {}),
	"Demo/Making": ("Demo / Process Audit", {}),
	"Proposal/Quotation": ("Proposal Sent", {}),
	"Got Ghosted": ("Stalled", {}),
	"Junk - Use Less": ("Lost", {"lost_reason": "Not a Real Opportunity"}),
	"Rethink - Diff Need": ("Lost", {"lost_reason": "Different Need"}),
}

LOST_REASON_MAP = {
	"Poor Fit": "Not ICP",
	"Unresponsive Prospect": "Unresponsive",
	# Names an early draft of this model created alongside CRM's own.
	"Price": "Pricing",
	"Chose Competitor": "Competition",
	"No Budget": "Budget Constraints",
	"No Decision / Timing": "Long Sales Cycle",
}

# Old source -> (channel, fields to fill where empty, on both leads and deals).
SOURCE_MAP = {
	"Cold Calling": ("Cold Call", {}),
	"Linkedin Outreach": ("LinkedIn Outreach", {}),
	"YT Video": ("YouTube", {}),
	"Reference": ("Customer Referral", {}),
	"Known": ("Personal Network", {}),
	"Website": ("Website - Unattributed", {}),
	"Web Form": ("Website - Unattributed", {}),
	"Campaign": ("Google Ads", {}),
	"Free Trial": ("Website - Unattributed", {"offer": "Free Trial"}),
	"Process Audit": ("Website - Unattributed", {"offer": "Process Audit"}),
	"Self Diagnose": ("Website - Unattributed", {"offer": "Self Diagnose"}),
	"Migration": ("Website - Unattributed", {"offer": "Migration Assessment"}),
	"Demo": ("Website - Unattributed", {"offer": "Demo Request"}),
	"Advertisement": ("Unattributed", {}),
	"Email": ("Cold Email (Apollo)", {}),
	"Mass Mailing": ("Cold Email (Apollo)", {}),
	"Exhibition": ("Exhibition / Event", {}),
	"Supplier Reference": ("Customer's Vendor", {}),
}


# onebook.app form answers -> CRM's own fields. Only exact fits: the wizard's
# "5-20" and "50+" span two CRM bands and stay unmapped rather than guessed.
WEBSITE_TEAM_SIZE_MAP = {"1-4": "1-10", "21-50": "11-50"}
WEBSITE_INDUSTRY_MAP = {
	"Education": "Education",
	"Trading": "Retail & Wholesale",
	"Retail": "Retail & Wholesale",
	"Manufacturing": "Manufacturing",
	"Healthcare": "Health Care",
	"Consultancy": "Consulting",
}
# The /tally page's form names, as the site wrote them into lead comments.
WEBSITE_FORM_OFFER_MAP = {"free consultation": "Demo Request", "book a demo": "Demo Request", "free process audit": "Process Audit"}
