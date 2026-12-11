"""The link to the United LMS.

The LMS is where joiners and buddies are added (its Learners page) and where they sign in. It calls
the API here, server to server, to add or link a person and to read their COMPASS state (views.py),
and it opens a person's COMPASS pages inside its own page with a short-lived signed link (sso.py).
Standalone COMPASS works as before; nothing here changes it.
"""
