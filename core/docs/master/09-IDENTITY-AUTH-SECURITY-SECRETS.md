# Identity, Authentication, Sessions, MFA and Secrets

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  


## Three user worlds

### System User
Internal Desk/Studio/platform operator identity.

### Portal User
Authenticated external customer/member/seller/buyer/community/app participant. Portal permission is separate from System User permission.

### Guest / Website Visitor
Anonymous/public identity that may access only explicitly public routes/actions.

Transition is explicit:

```text
Guest -> signup/login -> Portal User -> explicit privileged promotion -> System User
```

Do not create an ambiguous fourth “Website User account” when Portal User already means authenticated external user.

## Passwords

User login passwords are one-way hashed, never reversible and never viewable by Administrator or database operators through Galaxy. A generated temporary password may be displayed once before only its hash remains.

## Persistent sessions target

A production Session record supports:

```text
session id/token hash
user
created/last seen
idle expiry
absolute expiry
device/user-agent/IP context as policy permits
rotation
revocation
security event linkage
```

Browser session cookies use secure/httpOnly/same-site policy appropriate to deployment.

## MFA/2FA

Galaxy owns challenge state; providers transport messages only.

OTP policy can support numeric, alpha or alphanumeric codes, configurable length/case/ambiguous-character exclusions within secure minimums. Challenge records store a hash of the code, purpose, expiry, attempts/resends, status and context—never plaintext OTP.

Purposes include login, password/security changes, secret reveal, dangerous migrations, backup restore, MFA changes and other step-up operations.

Passkeys store public credentials; the private key remains on the authenticator/device.

## Managed Secret

Retrievable external credentials (SMTP/API/SFTP/provider tokens etc.) use an encrypted secret subsystem. The root encryption key must not live as ordinary data beside the ciphertext.

Secret reveal flow:

```text
permission
-> recent step-up/MFA/passkey if policy requires
-> server decrypt
-> one-time response
-> persistent security audit event
```

The browser never reads the database directly and never holds the encryption key.

## Secure defaults

```text
developer_mode = false
allow_server_scripts = false
raw SQL console = false
web Python/shell console = false
```

Developer Mode does not automatically enable Server Scripts.
