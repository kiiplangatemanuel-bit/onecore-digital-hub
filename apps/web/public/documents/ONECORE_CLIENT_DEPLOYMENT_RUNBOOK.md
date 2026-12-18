# OneCore Client Implementation & Deployment Runbook

**Owner:** OneCore Digital Hub  
**Classification:** Internal controlled reference  
**Version:** 1.0

# OneCore Client Implementation & Deployment Runbook

## 1. Qualify and register
Record client identity, sponsor, requested product, intended users, business goals, commercial authorization and target timeline. Do not create a production tenant before required approvals.

## 2. Discover and design
Capture workflows, roles, data sources, integrations, regulatory constraints, acceptance criteria, support expectations and hosting/domain requirements. Obtain client approval of scope and solution design.

## 3. Provision safely
Select the approved hosting topology for the engagement. Separate internal, QA/demo and client production environments. Create tenant/database/storage boundaries, domain and TLS configuration, environment configuration and monitoring. Never reuse a demo environment for production.

## 4. Configure
Pin an approved product release. Configure client branding, modules, organization structure, roles, permissions, workflows and integration adapter assignments. Client portals display the client's identity and “Powered by OneCore” linking to https://onecore.co.ke.

## 5. Create accounts
Create named user identities and send secure invitation or password-setup links. Do not send plaintext passwords or store them in documents. Require MFA for privileged roles where supported. Record account ownership and initial access validation.

## 6. Integrate and migrate
Configure providers using secret-manager references. Verify sandbox/production behavior as appropriate. Approve source-to-target data mappings, migrate authorized data, reconcile counts/totals and obtain client validation.

## 7. Test and train
Run functional, API, role, security, tenant-isolation, integration, backup/restore and browser tests relevant to the product. Record defects, retests and user acceptance. Train client administrators and users.

## 8. Approve and deploy
Confirm release identifier, migration status, monitoring, backup, recovery, rollback, support ownership, domain/TLS and customer go-live approval. Deployment must be performed by authorized staff and recorded in the audit trail.

## 9. Handover
Provide client-approved user/admin manuals, release notes, known limitations, support contacts, escalation path and agreed service terms. Do not include internal secrets or confidential OneCore architecture notes in the client pack.

## 10. Operate
Monitor availability and errors, manage incidents and support requests, patch vulnerabilities, schedule maintenance, test recovery, communicate releases and review service health.

## Required go-live evidence
Approved scope/design; configuration review; migration reconciliation; role and tenant-isolation tests; integration verification; UAT and training; backup/recovery and rollback checks; client go-live approval; handover receipt.

## Stop conditions
Stop deployment for unresolved critical security defects, failed tenant isolation, unverified financial/payment reconciliation, missing client approval, failed backup/recovery readiness or absent rollback/support ownership.


---
Powered by OneCore · https://onecore.co.ke
