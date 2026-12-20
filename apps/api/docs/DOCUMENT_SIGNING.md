# OneCore CEO document signing

## Cryptographic design

OneCore uses Ed25519 detached signatures. For legal documents and corporate contracts, the CEO signs a canonical manifest that binds the exact PDF SHA-256 to the immutable document fields, version and historical branding snapshot. For registered corporate files, the manifest binds the source-file SHA-256, document metadata and branding snapshot. The signature record stores the manifest SHA-256, source/PDF SHA-256, algorithm, key ID, public key, signature, CEO user ID, timestamp and private-storage object key. Signature rows are append-only; database triggers reject updates and deletes on PostgreSQL and SQLite. The signed PDF or source file remains in private object storage. Download and verification re-read the exact file bytes, recompute the manifest and verify both hashes and the Ed25519 signature before returning success.

The PDF includes the approved logo, stamp, contact details and CEO signature artwork pinned to the document version. Those visual assets are not the cryptographic signature; the detached Ed25519 record provides tamper evidence. The public `/api/v1/legal-documents/{slug}/verify` endpoint verifies the stored PDF and returns the public verification material.

Corporate contracts are rendered to branded PDFs using the logo, stamp and contact snapshot captured when the contract was created; the CEO Ed25519 signature covers the exact stored PDF bytes. Registered corporate files are signed through a canonical manifest containing the exact source-file SHA-256, document metadata and captured branding snapshot. The API verifies the stored source bytes against the registered digest before signing and rechecks both the source file and signed manifest during verification.

## Corporate document branding prerequisites

New corporate contracts and registered corporate documents fail closed unless the published OneCore company logo and official stamp are present and validated, and the official phone number, email address and postal address are configured. Each record captures the exact asset object keys, SHA-256 hashes, media versions, contact values and appearance/contact configuration versions at creation. Generated contract PDFs render from that snapshot; replacing current branding does not alter an existing document.

Legacy records without a complete snapshot cannot be signed. Reissue or re-register them after configuring the official branding. Do not backfill current logo, stamp or contact values onto older records because that would falsely represent historical branding.

## Key encryption setup

Generate a dedicated Fernet key:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Set the result as `DOCUMENT_SIGNING_ENCRYPTION_KEY` in the API secret manager for every API instance. Do not put the key in source control, a database, or client-side configuration. All instances that need to activate or verify signatures must use the same key. Back it up in the approved secret-management system. Losing it makes the encrypted signing private key unusable; rotating it requires an explicit re-encryption/key-rotation procedure.

If the setting is absent or malformed, signature activation fails closed with HTTP 503. The application does not generate or persist an unencrypted fallback key.

## Activation and signing workflow

1. Root Superadmin uploads the authorised CEO signature PNG and records the written authorisation reference. The upload is pending and cannot be used for publication.
2. The CEO signs in with MFA, reviews the asset and activates it from the Official Documents panel. Activation records the CEO identity, timestamp, reason and key ID and creates a versioned Ed25519 keypair. The private key is encrypted with the dedicated Fernet key before it is stored in the platform configuration table.
3. A document author creates a draft. An independent reviewer approves it; self-approval is rejected.
4. The CEO, using a current MFA-verified session and a different identity from the author, signs the exact approved version. The generated PDF bytes are stored privately and signed. A second signing attempt for the same document version is rejected.
5. A publisher may publish only after the detached signature and stored PDF bytes verify. Any subsequent edit creates a new draft version that must be independently approved and signed again.
6. The CEO may revoke the active signature. Revocation immediately blocks new signing and publication that requires a fresh active signature; it does not invalidate historical signatures or change previously issued document bytes.

## Verification and limitations

- Verify a published legal document with `GET /api/v1/legal-documents/{slug}/verify`.
- Download the exact signed PDF with `GET /api/v1/legal-documents/{slug}/pdf`.
- The signature is detached Ed25519 evidence over a canonical manifest that includes the exact PDF/source-file hash and document payload, not a PAdES embedded PDF signature. A verifier can independently hash the downloaded file and verify the returned manifest/signature with the returned public key.
- A cryptographic signature proves that the stored bytes have not changed since signing and identifies the OneCore account that signed them. It does not by itself establish legal authority, consent, or statutory e-signature compliance. Keep the board/authorisation evidence and obtain Kenyan legal counsel review for the intended execution workflow.
- Historical branding is pinned in each legal document, contract and registered corporate document record. Replacing current company branding does not rewrite those snapshots.
