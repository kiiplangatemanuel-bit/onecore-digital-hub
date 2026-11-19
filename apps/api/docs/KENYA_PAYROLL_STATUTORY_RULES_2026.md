# Kenya payroll statutory reference — checked 19 November 2026

This document records the statutory inputs reviewed for the Kenya payroll test configuration. It is not legal advice or a blanket compliance certification. Each organisation must approve an effective-dated rule set, confirm employee-specific tax declarations and exemptions, and re-check official notices before each payroll period.

## PAYE

KRA's published monthly individual tax bands are:

| Monthly taxable income band (KES) | Rate |
|---|---:|
| 0–24,000 | 10% |
| 24,000–32,333 | 25% |
| 32,333–500,000 | 30% |
| 500,000–800,000 | 32.5% |
| Above 800,000 | 35% |

Resident personal relief: KES 2,400 per month. The payroll rule engine stores bands and reliefs in the approved, effective-dated rule set; it does not hardcode them in the calculation path.

KRA also publishes:
- Insurance relief at 15% of eligible premiums, capped at KES 60,000 annually (KES 5,000 monthly).
- Allowable pension/provident contributions up to KES 30,000 monthly.
- Mortgage interest deduction up to KES 30,000 monthly, subject to statutory eligibility.
- Post-retirement medical fund deduction up to KES 15,000 monthly.
- SHIF and Affordable Housing Levy deductions when determining taxable employment income.

Official sources:
- https://www.kra.go.ke/individual/filing-paying/types-of-taxes/individual-income-tax
- https://www.kra.go.ke/helping-tax-payers/faqs/more-about-paye

## NSSF — Year 4 rates from February 2026

The official Year 4 notice sets:
- Lower Earnings Limit / Tier I ceiling: KES 9,000.
- Upper Earnings Limit: KES 108,000.
- Employee contribution: 6% of pensionable earnings, tiered across the limits.
- Employer contribution: matching 6%.
- Maximum employee contribution: KES 6,480 monthly.
- Maximum employer contribution: KES 6,480 monthly.
- Combined maximum: KES 12,960 monthly.

The approved payroll rule set represents Tier I as KES 0–9,000 and Tier II as KES 9,000–108,000, each at 6%. The effective date is 1 February 2026; do not apply Year 4 limits to earlier periods.

Official sources:
- https://www.nssf.or.ke/notice-to-employers-year-4-2026-nssf-contribution-rates/notice
- https://www.mygov.go.ke/sites/default/files/2026-02/Notice%20To%20Employers%20%E2%80%94%20Year%204%20%282026%29%20NSSF%20Contribution%20Rates%20.pdf

## SHIF

For salaried households, the Social Health Insurance Regulations provide a contribution of 2.75% of gross salary or wages, subject to a minimum monthly amount of KES 300. The effective-dated rule set stores both the rate and minimum.

Official source:
- https://new.kenyalaw.org/akn/ke/act/ln/2024/49/eng%402024-09-20/source

## Affordable Housing Levy

KRA states that the employee and employer each contribute 1.5% of gross monthly salary. KRA's published definition of gross monthly salary includes basic salary and regular cash allowances, and excludes non-cash benefits and irregular items such as bonuses, gratuity, pension and terminal dues.

The payroll calculator therefore uses a distinct AHL base:
- prorated basic salary, less unpaid-leave salary deduction; plus
- regular recurring cash allowances.

It excludes recurring non-cash benefits, overtime and one-off earnings. The AHL base and both contributions are preserved in the calculation snapshot for payslip explanation and audit.

Official sources:
- https://www.kra.go.ke/news-center/public-notices/2099-collection-of-the-affordable-housing-levy-2
- https://www.kra.go.ke/news-center/public-notices/1979-affordable-housing-levy-ahl

## Operational controls

1. Keep every rule set effective-dated, source-linked, submitted and independently approved.
2. Do not change a rule set already used by a calculated payroll; create a new version and use a controlled rerun or adjustment.
3. Preserve the exact rule-set version and full component breakdown on every payslip.
4. Do not treat test fixture evidence as a live employer compliance approval.
5. Confirm current notices and individual eligibility before production payroll and statutory remittance.
