"""Forgotten password: `python -m fullscope.auth.reset` deletes the account and its sessions.

Other data stays. Opening Fullscope then asks for setup again, with a new code in the log.
"""

from fullscope.auth import service
from fullscope.db import SessionLocal

if __name__ == "__main__":
    with SessionLocal() as db:
        service.reset_account(db)
    print("Account deleted. Open Fullscope to set it up again; the setup code is in the log.")
