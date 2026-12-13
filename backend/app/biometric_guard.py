"""Serialize short biometric mutations/final delivery in the supported one worker."""
from functools import wraps
from threading import Lock

biometric_gate = Lock()


def biometric_write(function):
    @wraps(function)
    def guarded(*args, **kwargs):
        with biometric_gate:
            return function(*args, **kwargs)
    return guarded
