"""tvtolk - a small NLZiet gateway for machines on your own network.

Design invariant, and the reason this package is allowed to exist:

    Nothing here decrypts anything.

We fetch a DASH manifest and a licence URL from NLZiet and hand both to a
player that owns a Widevine CDM - a browser through EME, or Kodi through
inputstream.adaptive. Segments are relayed byte for byte with the headers
NLZiet expects. There is no key exchange code in this tree, and a change
that needs one is a change in the wrong direction.

Everything else (login, token refresh, channel metadata, EPG) is ordinary
client work against the account the user already pays for.
"""

__version__ = "0.2.0"

import os as _os

# The project was called nlzietd: an old NLZIETD_* setting still counts, unless
# the TVTOLK_* one is set too.
for _key, _value in list(_os.environ.items()):
    if _key.startswith("NLZIETD_"):
        _os.environ.setdefault("TVTOLK_" + _key[len("NLZIETD_"):], _value)
