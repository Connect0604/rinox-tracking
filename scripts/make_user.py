#!/usr/bin/env python3
"""Make a login entry for index.html:  python3 scripts/make_user.py <username> <password>
Paste the printed line into AUTH_USERS (and keep the same AUTH_SALT)."""
import hashlib, re, sys
SALT = re.search(r'AUTH_SALT\s*=\s*"([^"]+)"', open(__file__.rsplit("/scripts/",1)[0] + "/index.html").read()).group(1)
u, pw = sys.argv[1].strip().lower(), sys.argv[2]
print('  { u:"%s", h:"%s" },' % (u, hashlib.sha256((SALT + ":" + u + ":" + pw).encode()).hexdigest()))
