"""Insights: the RevOps dashboards on CRM's Insights page.

One module per tab (marketing, funnel, sales, economics, activity, quality),
each a class built from a `Scope` (the filters and who is asking) that returns
plain dicts. `api.get` is the only whitelisted entry point.

Reads go through `data.Reader`, which applies the asking user's CRM permissions
and skips doctypes and fields other areas have not installed yet, so a tab
shows "no data yet" instead of failing.
"""
