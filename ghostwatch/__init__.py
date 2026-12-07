"""ghostwatch: monitor job-board data quality.

Flags likely ghost / evergreen postings from daily snapshots of public
job-board APIs (Greenhouse, Ashby, Lever), and audits a list of job-search
matches for closed postings, wrong "posted" dates and suspicious apply links.
Standard library only. Every flag carries a plain-English reason.
"""
__version__ = "0.3.0"
