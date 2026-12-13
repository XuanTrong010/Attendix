"""Single-process account gates; matches the supported one-worker deployment."""
from functools import wraps
from threading import RLock, Lock

_registry = RLock()
_gates = {}


def account_gate(account_id):
    with _registry:
        return _gates.setdefault(account_id, Lock())


def guarded_teacher_write(function):
    @wraps(function)
    def wrapped(db, body, make_hash, account_id=None):
        with account_gate(account_id):
            return function(db, body, make_hash, account_id)
    return wrapped


def guarded_account_write(function):
    @wraps(function)
    def wrapped(db, actor, *args, **kwargs):
        with account_gate(actor.account_id):
            return function(db, actor, *args, **kwargs)
    return wrapped
