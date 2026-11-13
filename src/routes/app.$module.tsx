import { useMemo, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, RefreshCw, Plus, Database, ShieldCheck, Play, Upload, Download, KeyRound, Users, FileText } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section, EmptyNotice } from "@/components/site/blocks";
import { apiRequest, apiUpload, describeApiError, getAccessToken, getActiveOrganizationId } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

type Action = { label: string; method?: string; path: string; body?: string; requiresReason?: boolean };
type Resource = { id: string; label: string; endpoint: string | ((org: string) => string); createPath?: string; payload?: string; actions?: Action[]; branchScoped?: boolean; requiresReason?: boolean };
type ModuleConfig = { title: string; description: string; resources: Resource[] };

const json = (value: unknown) => JSON.stringify(value, null, 2);
const resource = (id: string, label: string, endpoint: string, createPath?: string, payload?: unknown, actions: Action[] = []): Resource =>
  ({ id, label, endpoint, createPath, payload: payload ? json(payload) : "{}", actions });
const branchResource = (id: string, label: string, endpoint: string, createPath?: string, payload?: unknown, actions: Action[] = []): Resource =>
  ({ ...resource(id,label,endpoint,createPath,payload,actions), branchScoped:true });
const modules: Record<string, ModuleConfig> = {
  billing: { title: "Billing & Subscriptions", description: "Manage subscriptions, invoice approvals, receivables, payables and payment records.", resources: [
    resource("invoices","Invoices","/accounting/invoices","/accounting/invoices",{invoice_type:"receivable",contact_id:1,invoice_number:"INV-2026-001",issue_date:"2026-11-13",due_date:"2026-12-13",currency:"KES",control_account_id:1,lines:[{description:"Service",quantity:"1",unit_price:"1000",account_id:1,tax_rate:"0"}]},[
      {label:"Submit for approval",path:"/accounting/invoices/{id}/submit-for-approval"},
      {label:"Post invoice",path:"/accounting/invoices/{id}/post"},
      {label:"Cancel invoice",path:"/accounting/invoices/{id}/cancel"},
      {label:"Record payment",path:"/accounting/invoices/{id}/payments",body:json({payment_account_id:1,amount:"1000.00",payment_date:"2026-11-13",reference:"BANK-REF",idempotency_key:"replace-with-unique-key"})},
      {label:"Approval decision",path:"/accounting/invoices/{id}/approval-decision",body:json({decision:"approved",note:"Reviewed"})},{label:"Create credit note",path:"/accounting/invoices/{id}/credit-notes",body:json({credit_note_number:"CN-001",issue_date:"2026-11-13",reason:"Approved credit",idempotency_key:"credit-note-001",lines:[{invoice_line_id:1,quantity:"1"}]})}
    ]),
    resource("aging","Receivables & Payables Aging","/accounting/aging"),
    resource("plans","Available Subscription Plans","/subscription-plans"),
    resource("subscription","Current & Previous Subscriptions","/subscriptions/current","/subscriptions",{plan_id:1,auto_renew:false},[{label:"Cancel subscription",path:"/subscriptions/{id}/cancel"}]),
    resource("subscription-payments","Subscription Payment Records","/subscriptions/payments","",{},[
      {label:"Submit payment reference",path:"/subscriptions/{id}/payments",body:json({method:"mpesa",external_reference:"REPLACE-MPESA-RECEIPT",idempotency_key:"replace-with-unique-key"})}
    ])
  ]},
  finance: { title:"Finance & Accounting", description:"Use your chart of accounts, journals, financial statements, bank reconciliation and multi-currency controls.", resources:[
    resource("accounts","Chart of Accounts","/accounting/accounts","/accounting/accounts",{code:"1000",name:"Cash at Bank",account_type:"asset"}),
    resource("journals","Journal Entries","/accounting/journals","/accounting/journals",{entry_date:"2026-11-13",reference:"JV-001",memo:"Opening journal",lines:[{account_id:1,description:"Debit",debit:"1000.00",credit:"0"},{account_id:2,description:"Credit",debit:"0",credit:"1000.00"}]}),
    resource("trial-balance","Trial Balance","/accounting/trial-balance"),
    resource("statements","Financial Statements","/accounting/financial-statements"),
    resource("cash-flow","Cash Flow","/accounting/cash-flow?start_date=2026-01-01&end_date=2026-12-31"),
    resource("fx-rates","FX Rates","/accounting/fx/rates","/accounting/fx/rates",{currency:"USD",rate_date:"2026-11-13",units_per_base:"129.50",source:"Treasury",reference:"FX-REF-001"}),
    resource("fx-postings","FX Postings","/accounting/fx/postings","/accounting/fx/postings",{rate_id:1,entry_date:"2026-11-13",foreign_amount:"100",debit_account_id:1,credit_account_id:2,reference:"FX-001",memo:"USD transaction",idempotency_key:"fx-posting-001"}),
    resource("fx-revaluations","FX Revaluations","/accounting/fx/revaluations","/accounting/fx/revaluations",{currency:"USD",valuation_date:"2026-11-13",closing_rate:"129.50",closing_rate_source:"Central Bank",closing_rate_reference:"CBK-REF",fx_gain_account_id:1,fx_loss_account_id:2,positions:[{account_id:3,position_type:"asset",foreign_balance:"100",carrying_base_amount:"12000"}],idempotency_key:"fx-revalue-001"}),
    resource("bank-statements","Bank Statements","/accounting/bank-statements","/accounting/bank-statements",{bank_account_id:1,statement_reference:"BANK-001",start_date:"2026-11-01",end_date:"2026-11-30",opening_balance:"0",closing_balance:"0",lines:[{transaction_date:"2026-11-13",description:"Bank transaction",reference:"BANK-REF",amount:"1000.00"}]},[{label:"Match statement line",path:"/accounting/bank-statements/{id}/match",body:json({statement_line_id:1,journal_line_id:1})},{label:"Reconcile statement",path:"/accounting/bank-statements/{id}/reconcile"}]),
    resource("fiscal-periods","Fiscal Periods","/accounting/fiscal-periods","/accounting/fiscal-periods",{code:"FY2026",start_date:"2026-01-01",end_date:"2026-12-31"},[{label:"Check close readiness",method:"GET",path:"/accounting/fiscal-periods/{id}/close-check"},{label:"Close fiscal period",path:"/accounting/fiscal-periods/{id}/close"}]),
    resource("fx-settlements","FX Settlements","/accounting/fx/settlements","/accounting/fx/settlements",{currency:"USD",settlement_date:"2026-11-13",position_type:"asset",foreign_amount:"100",carrying_base_amount:"12000",settlement_rate:"129.50",settlement_rate_source:"Treasury",position_account_id:1,bank_account_id:2,fx_gain_account_id:3,fx_loss_account_id:4,reference:"FX-SET-001",idempotency_key:"fx-settlement-001"}),
    resource("fixed-assets","Fixed Assets","/accounting/fixed-assets","/accounting/fixed-assets",{asset_code:"FA-001",name:"Equipment",acquisition_date:"2026-11-13",cost:"100000",salvage_value:"10000",useful_life_months:60,asset_account_id:1,accumulated_depreciation_account_id:2,depreciation_expense_account_id:3,payment_account_id:4},[{label:"Run depreciation",path:"/accounting/fixed-assets/{id}/depreciation",body:json({period_date:"2026-11-30",idempotency_key:"depreciation-001"})}])
  ]},
  hr: { title:"HR & Payroll", description:"Employee administration, leave, attendance, payroll runs, statutory batches and payment controls.", resources:[
    resource("employees","Employees","/hr/employees","/hr/employees",{employee_number:"EMP-001",first_name:"First",last_name:"Last",email:"employee@example.com",phone:"+254700000000",department:"Operations",job_title:"Officer",employment_type:"permanent",hire_date:"2026-01-01",base_salary:"50000",currency:"KES",recurring_allowances:{},recurring_benefits:{},pension_contribution:"0",scheduled_minutes_per_day:480},[{label:"Request leave",path:"/hr/employees/{id}/leave",body:json({leave_type:"annual",start_date:"2026-12-01",end_date:"2026-12-05",days:"5",reason:"Annual leave"})},{label:"Add payroll adjustment",path:"/hr/employees/{id}/payroll-adjustments",body:json({adjustment_type:"earning",amount:"1000",effective_date:"2026-11-30",description:"Allowance",reason:"Approved adjustment",idempotency_key:"payroll-adjust-001"})}]),
    resource("leave","Leave Requests","/hr/leave-requests","",{},[{label:"Approve or reject leave",path:"/hr/leave-requests/{id}/decision",body:json({decision:"approved",note:"Approved"})}]),
    resource("attendance","Attendance","/hr/attendance","/hr/attendance",{employee_id:1,work_date:"2026-11-13",clock_in:"2026-11-13T08:00:00+03:00",clock_out:"2026-11-13T17:00:00+03:00",break_minutes:60,scheduled_minutes:480,idempotency_key:"attendance-001"},[{label:"Approve or reject attendance",path:"/hr/attendance/{id}/decision",body:json({decision:"approved",note:"Reviewed"})}]),
    resource("rule-sets","Payroll Rule Sets","/payroll/rule-sets","/payroll/rule-sets",{effective_from:"2026-01-01",effective_to:null,currency:"KES",paye_bands:[],personal_relief:"0",pension_tax_deductible_limit:"0",nssf_tiers:[],shif_rate:"0",housing_levy_employee_rate:"0",housing_levy_employer_rate:"0",source_evidence:[]},[
      {label:"Submit rule set",path:"/payroll/rule-sets/{id}/submit"},{label:"Approve rule set",path:"/payroll/rule-sets/{id}/approve"}
    ]),
    resource("payroll-runs","Payroll Runs","/payroll/runs","/payroll/runs",{period_start:"2026-11-01",period_end:"2026-11-30",employee_ids:[1],idempotency_key:"payroll-run-001"},[
      {label:"Submit payroll",path:"/payroll/runs/{id}/submit"},{label:"Approve payroll",path:"/payroll/runs/{id}/approve"},
      {label:"Mark paid",path:"/payroll/runs/{id}/mark-paid",body:json({payment_reference:"BANK-REF"})},
      {label:"Post to accounting",path:"/payroll/runs/{id}/post-to-accounting"}
    ]),
    resource("payment-batches","Payroll Payment Batches","/payroll/payment-batches","/payroll/payment-batches",{payroll_run_ids:[1],idempotency_key:"payroll-batch-001"},[
      {label:"Submit batch",path:"/payroll/payment-batches/{id}/submit"},{label:"Approve batch",path:"/payroll/payment-batches/{id}/approve"},
      {label:"Cancel batch",path:"/payroll/payment-batches/{id}/cancel"},{label:"Record batch settlements",path:"/payroll/payment-batches/{id}/settlements",body:json({items:[{payroll_run_id:1,payment_reference:"BANK-REF-001"}]})}
    ]),
    resource("statutory","Statutory Remittance Batches","/payroll/statutory-batches","/payroll/statutory-batches",{payroll_run_ids:[1],idempotency_key:"statutory-batch-001"},[
      {label:"Submit batch",path:"/payroll/statutory-batches/{id}/submit"},{label:"Approve batch",path:"/payroll/statutory-batches/{id}/approve"},
      {label:"Record confirmed payment",path:"/payroll/statutory-batches/{id}/record-payment",body:json({payment_reference:"BANK-REF",payment_date:"2026-11-30",paid_amount:"1000.00",bank_account_id:1,paye_payable_account_id:2,nssf_payable_account_id:3,shif_payable_account_id:4,housing_levy_payable_account_id:5,pension_payable_account_id:6})}
    ])
  ]},
  crm: { title:"CRM & Sales", description:"Manage contacts, leads, activities, quotes, orders, campaigns and sales forecasts.", resources:[
    resource("contacts","Contacts","/crm/contacts","/crm/contacts",{full_name:"Customer Name",email:"customer@example.com",phone:"+254700000000",company:"Customer Company",notes:""}),
    resource("leads","Leads & Pipeline","/crm/leads","/crm/leads",{title:"New opportunity",source:"website",stage:"new",estimated_value:"10000",currency:"KES",next_step:"Contact prospect"},[
      {label:"Update lead stage",method:"PATCH",path:"/crm/leads/{id}/stage",body:json({stage:"qualified"})}
    ]),
    resource("activities","Activities","/crm/activities","/crm/activities",{activity_type:"call",subject:"Follow up",notes:"Discuss proposal"}),
    resource("quotes","Quotes","/crm/quotes","/crm/quotes",{contact_id:1,quote_number:"QT-001",currency:"KES",issue_date:"2026-11-13",valid_until:"2026-12-13",lines:[{description:"Service",quantity:"1",unit_price:"1000",tax_rate:"0"}]},[
      {label:"Issue quote",path:"/crm/quotes/{id}/issue"},{label:"Accept quote",path:"/crm/quotes/{id}/accept"},
      {label:"Convert to order",path:"/crm/quotes/{id}/convert-to-order",body:json({order_number:"SO-001"})}
    ]),
    resource("orders","Sales Orders","/crm/orders"),
    resource("campaigns","Campaigns","/crm/campaigns","/crm/campaigns",{campaign_number:"CMP-001",name:"Campaign",channel:"email",message:"Campaign message"}),
    resource("forecast","Sales Forecast","/crm/forecast")
  ]},
  inventory: { title:"Inventory Management", description:"Manage products, stock movements, warehouses, transfers, reservations, stocktakes and replenishment.", resources:[
    resource("products","Products","/inventory/products","/inventory/products",{sku:"SKU-001",name:"Product",description:"",unit:"unit",sale_price:"100",cost_price:"70",tax_rate:"0"},[{label:"Update cost price",method:"PATCH",path:"/inventory/products/{id}/cost-price",body:json({cost_price:"70.00"})},{label:"Update tax rate",method:"PATCH",path:"/inventory/products/{id}/tax-rate",body:json({tax_rate:"16.0000"})}]),
    resource("stock","Stock Balances","/inventory/stock","",{},[{label:"Set reorder rule",method:"PUT",path:"/inventory/reorder-rules",body:json({warehouse_id:1,product_id:1,minimum_quantity:"5",maximum_quantity:"50",lead_time_days:7})}]),
    resource("movements","Stock Movements","/inventory/movements","/inventory/movements",{product_id:1,movement_type:"adjustment",quantity_delta:"1",reference:"ADJ-001",idempotency_key:"stock-movement-001"}),
    resource("warehouses","Warehouses","/inventory/warehouses","/inventory/warehouses",{branch_id:"REPLACE-WITH-BRANCH-ID",code:"MAIN",name:"Main Warehouse"}),
    resource("transfers","Stock Transfers","/inventory/transfers","/inventory/transfers",{source_warehouse_id:1,destination_warehouse_id:2,lines:[{product_id:1,quantity:"1"}]},[
      {label:"Dispatch transfer",path:"/inventory/transfers/{id}/dispatch",body:json({reference:"TR-001"})},
      {label:"Receive transfer",path:"/inventory/transfers/{id}/receive"}
    ]),
    resource("reservations","Reservations","/inventory/reservations","/inventory/reservations",{product_id:1,warehouse_id:1,source_type:"sales_order",source_reference:"SO-001",quantity:"1",expires_at:"2026-11-14T00:00:00Z",idempotency_key:"reservation-001"},[
      {label:"Consume reservation",path:"/inventory/reservations/{id}/consume"},{label:"Release reservation",path:"/inventory/reservations/{id}/release"}
    ]),
    resource("batches","Inventory Batches","/inventory/batches","/inventory/batches/receive",{product_id:1,warehouse_id:1,lot_number:"BATCH-001",quantity:"10",unit_cost:"70",idempotency_key:"batch-receipt-001"},[{label:"Issue batch stock",path:"/inventory/batches/issue",body:json({product_id:1,warehouse_id:1,quantity:"1",method:"FEFO",idempotency_key:"batch-issue-001"})},{label:"Set batch status",method:"PATCH",path:"/inventory/batches/{id}/status",body:json({status:"quarantined",reason:"Quality hold"})}]),
    resource("stocktakes","Stocktakes","/inventory/stocktakes","/inventory/stocktakes",{warehouse_id:1,note:"Monthly count",lines:[{product_id:1,counted_quantity:"10"}]},[
      {label:"Approve stocktake",path:"/inventory/stocktakes/{id}/approve"}
    ]),
    resource("replenishment","Replenishment","/inventory/replenishment","",{},[{label:"Draft replenishment requisitions",path:"/inventory/replenishment/draft-requisitions",body:json({idempotency_key:"replenishment-draft-001"})}]),
    resource("price-lists","Price Lists","/inventory/price-lists","/inventory/price-lists",{name:"Retail Price List",currency:"KES",branch_id:null,starts_at:null,ends_at:null},[{label:"Set price list prices",method:"PUT",path:"/inventory/price-lists/{id}/prices",body:json({prices:[{product_id:1,unit_price:"100.00",promotion_percent:"0"}]})}]),
    resource("valuation","Inventory Valuation","/inventory/valuation"),
    resource("alerts","Inventory Alerts","/inventory/alerts")
  ]},
  pos: { title:"Point of Sale", description:"Operate retail shifts, catalogue, customers, device approvals, settlement and reconciliation.", resources:[
    resource("catalog","POS Catalogue","/pos/catalog"),
    resource("current","Current Shift","/pos/shifts/current","/pos/shifts/open",{branch_id:"REPLACE-WITH-BRANCH-ID",opening_cash:"0"},[{label:"Close shift",path:"/pos/shifts/{id}/close",body:json({closing_cash:"0.00",cash_count:{"1":0},note:"Shift closed"})},{label:"Review shift",path:"/pos/shifts/{id}/review",body:json({decision:"approve",note:"Reconciled and checked"})},{label:"Get shift reconciliation",method:"GET",path:"/pos/shifts/{id}/reconciliation"},{label:"Record cash movement",path:"/pos/shifts/{id}/cash-movements",body:json({movement_type:"cash_in",amount:"100.00",reason:"Float top-up",reference:"FLOAT-001",idempotency_key:"pos-cash-move-001"})}]),
    resource("report","POS Operations Report","/pos/operations/report"),
    resource("devices","POS Devices","/pos/devices","/pos/devices/register",{device_key:"REPLACE-WITH-UNIQUE-DEVICE-KEY",branch_id:"REPLACE-WITH-BRANCH-ID",name:"POS Terminal",platform:"browser"},[
      {label:"Approve device",path:"/pos/devices/{id}/approve"},{label:"Revoke device",path:"/pos/devices/{id}/revoke"}
    ]),
    resource("customers","POS Customers","/pos/customers","/pos/customers",{full_name:"Customer",phone:"+254700000000",email:"customer@example.com"}),
    resource("conflicts","Offline Conflicts","/pos/conflicts","",{},[{label:"Resolve offline conflict",path:"/pos/conflicts/{id}/resolve",body:json({decision:"accept_server",note:"Reviewed with server data"})}]),
    resource("sales","Sales Transactions","/pos/sales","/pos/sync",{client_transaction_id:"pos-sale-000001",shift_id:1,branch_id:"REPLACE-WITH-BRANCH-ID",customer_id:null,loyalty_points_redeemed:0,currency:"KES",offline_created_at:"2026-11-13T10:00:00+03:00",lines:[{product_id:1,quantity:"1",discount_percent:"0"}],payments:[{method:"cash",amount:"100.00",provider_reference:""}]},[{label:"Verify payment settlement",path:"/pos/payments/{id}/verify-settlement",body:json({provider_reference:"MPESA-REF",evidence_note:"Confirmed in provider statement"})},{label:"Create return",path:"/pos/sales/{id}/returns",body:json({client_return_id:"pos-return-000001",reason:"Customer returned damaged item",lines:[{sale_line_id:1,quantity:"1"}],refunds:[{method:"cash",amount:"100.00",provider_reference:"REFUND-001"}]})}]),
    resource("loyalty","Loyalty Reward Policy","/pos/loyalty/reward-policy","",{},[{label:"Save reward policy",method:"PUT",path:"/pos/loyalty/reward-policy",body:json({earn_points_per_100_units:1,points_per_currency_unit:100,max_redemption_percent:"50.00",is_active:true})}]),
    resource("sync","Offline Sync Monitor","/pos/sync/monitor")
  ]},
  procurement: { title:"Procurement", description:"Supplier management, requisitions, purchase orders, goods receiving, settlements and reconciliation.", resources:[
    resource("suppliers","Suppliers","/procurement/suppliers","/procurement/suppliers",{name:"Supplier",email:"supplier@example.com",phone:"+254700000000",tax_pin:""}),
    resource("orders","Purchase Orders","/procurement/orders","/procurement/orders",{supplier_id:1,currency:"KES",notes:"",lines:[{product_id:1,quantity:"1",unit_cost:"1000"}]},[
      {label:"Approve order",path:"/procurement/orders/{id}/approve"},{label:"Cancel order",path:"/procurement/orders/{id}/cancel"},
      {label:"Create goods receipt",path:"/procurement/orders/{id}/goods-receipts",body:json({lines:[{line_id:1,quantity:"1",idempotency_key:"goods-receipt-001"}]})}
    ]),
    resource("requisitions","Requisitions","/procurement/requisitions","/procurement/requisitions",{justification:"Office supplies required for operations",lines:[{product_id:1,quantity:"1"}]},[
      {label:"Submit requisition",path:"/procurement/requisitions/{id}/submit"},{label:"Approve requisition",path:"/procurement/requisitions/{id}/approve"},
      {label:"Reject requisition",path:"/procurement/requisitions/{id}/reject",body:json({reason:"Rejected"})}
    ]),
    resource("receipts","Goods Receipts","/procurement/goods-receipts"),
    resource("settlements","Supplier Settlements","/procurement/supplier-settlements","/procurement/supplier-settlements",{supplier_id:1,payment_account_id:1,payment_date:"2026-11-13",provider:"bank_transfer",provider_reference:"BANK-REF",reference:"SUP-PAY-001",idempotency_key:"supplier-settlement-001",allocations:[{invoice_id:1,amount:"1000.00"}]},[{label:"Verify supplier settlement",path:"/procurement/supplier-settlements/{id}/verify",body:json({provider_reference:"BANK-REF",verification_note:"Matched against bank statement"})}]),
    resource("supplier-statements","Supplier Statements","/procurement/supplier-statements","/procurement/supplier-statements",{supplier_id:1,statement_reference:"STMT-001",start_date:"2026-11-01",end_date:"2026-11-30",opening_balance:"0",closing_balance:"0",lines:[{transaction_date:"2026-11-13",description:"Supplier statement line",reference:"STMT-LINE-001",amount:"1000.00"}]},[{label:"Match supplier statement line",path:"/procurement/supplier-statements/{id}/lines/{line_id}/match",body:json({invoice_id:1})},{label:"Reconcile supplier statement",path:"/procurement/supplier-statements/{id}/reconcile"}]),
    resource("delegations","Approval Delegations","/procurement/approval-delegations","/procurement/approval-delegations",{principal_user_id:1,delegate_user_id:2,starts_at:"2026-11-13T00:00:00Z",ends_at:"2026-11-20T00:00:00Z",reason:"Temporary leave cover"}),
    resource("reconciliation","Procurement Reconciliation","/procurement/accounting-reconciliation")
  ]},
  documents: { title:"Files & Document Management", description:"Private organization folders and files with malware scanning, controlled downloads and expiring share links.", resources:[
    resource("files","Files & Folders","/files","/files/folders",{name:"New folder",parent_id:null},[
      {label:"Download file",method:"GET",path:"/files/{id}/download"},{label:"List file versions",method:"GET",path:"/files/{id}/versions"},{label:"Rename or move",method:"PATCH",path:"/files/{id}",body:json({name:"renamed-document.pdf",parent_id:null})},{label:"Create expiring share",path:"/files/{id}/shares",body:json({expires_in_hours:24,max_downloads:1})},
      {label:"Delete file or folder",method:"DELETE",path:"/files/{id}"}
    ]),
    resource("shares","Active & Revoked Shares","/files/shares","",{},[
      {label:"Revoke share",path:"/files/shares/{id}/revoke"}
    ])
  ]},
  reports: { title:"Reports & Analytics", description:"Live tenant reports, financial statements, forecasts, operational summaries and audit history.", resources:[
    resource("audit","Audit History","/operations/audit?limit=200"),
    resource("statements","Financial Statements","/accounting/financial-statements"),
    resource("aging","Invoice Aging","/accounting/aging"),
    resource("cashflow","Cash Flow","/accounting/cash-flow?start_date=2026-01-01&end_date=2026-12-31"),
    resource("inventory","Inventory Valuation","/inventory/valuation"),
    resource("pos","POS Operations","/pos/operations/report"),
    resource("campaign-roi","Campaign ROI","/crm/campaigns/roi"),
    resource("forecast","Advanced Sales Forecast","/crm/forecast/advanced"),
    resource("supplier-performance","Supplier Performance","/procurement/supplier-performance")
  ]},
  developer: { title:"Developer API Keys", description:"Issue and revoke organization API credentials. Secret values are shown once at creation and are never retrievable later.", resources:[
    {id:"keys",label:"API Keys",endpoint:(org)=>`/developer/api-keys?organization_id=${encodeURIComponent(org)}`,createPath:"/developer/api-keys",payload:json({organization_id:Number(getActiveOrganizationId()),name:"Integration key",environment:"sandbox",scopes:["organization:read"],expires_in_days:90}),actions:[
      {label:"Revoke API key",path:"/developer/api-keys/{id}/revoke"},{label:"View usage",path:"/developer/api-keys/{id}/usage"}
    ]}
  ]},
  "customer-admin": { title:"Customer Administration", description:"Manage organization members, role assignments, branch access, invitations and organization configuration.", resources:[
    resource("members","Organization Members","/members","",{},[
      {label:"Update member role and access",method:"PATCH",path:"/members/{id}",body:json({role:"viewer",branch_scope:"*",is_active:true})}
    ]),
    resource("invitations","Invitations","/invitations","/invitations",{email:"new.member@example.com",role:"staff",branch_scope:"*"},[
      {label:"Revoke invitation",method:"DELETE",path:"/invitations/{id}"}
    ]),
    resource("branches","Branches","/branches","/branches",{code:"BR-01",name:"New Branch",address:""}),
    resource("domains","Organization Domains","/domains","/domains",{hostname:"portal.example.com"},[
      {label:"Verify DNS",path:"/domains/{id}/verify"},{label:"Set as primary",path:"/domains/{id}/primary"}
    ])
  ]},
  school: { title:"School Management", description:"Live school administration and CBC academic workflows with branch-scoped records and backend approval rules.", resources:[
    resource("dashboard","School Dashboard","/school/dashboard"),
    resource("classes","Classes & Streams","/school/classes","/school/classes",{name:"",stream:"",academic_year:0,branch_id:""},[
      {label:"Record daily attendance",path:"/school/attendance",body:json({class_id:0,attendance_date:"",entries:[{learner_id:0,status:"present",note:""}]})},
      {label:"List class report cards",method:"GET",path:"/school/classes/{id}/report-cards"},
      {label:"Bulk learner promotion or transfer",path:"/school/promotions/bulk",body:json({source_class_id:0,target_class_id:0,effective_date:"",learner_ids:[],reason:"",change_type:"promotion",skip_ineligible:false})}
    ]),
    resource("learners","Learners & Admissions","/school/learners","/school/admissions",{admission_number:"",first_name:"",last_name:"",branch_id:"",class_id:null,guardian_name:"",guardian_phone:""},[
      {label:"Admit learner",path:"/school/learners/{id}/admit"},
      {label:"View learner transcript",method:"GET",path:"/school/transcripts/{id}"}
    ]),
    resource("subjects","Subjects","/school/subjects","/school/subjects",{code:"",name:""}),
    resource("assessments","Assessments & Marks","/school/assessments","/school/assessments",{class_id:0,subject_id:0,title:"",academic_year:0,term:"",maximum_score:"",weight:"1"},[
      {label:"Enter or update marks",method:"PUT",path:"/school/assessments/{id}/marks",body:json({marks:[{learner_id:0,score:0,comment:""}]})},
      {label:"Moderate assessment",path:"/school/assessments/{id}/moderation",body:json({assessment_id:0,decision:"approve",reason:"",mark_ids:[]})},
      {label:"Publish assessment results",path:"/school/assessments/{id}/publish"},
      {label:"Get assessment results",method:"GET",path:"/school/assessments/{id}/results"}
    ]),
    resource("exam-timetables","Exam Timetables","/school/exam-timetables","/school/exam-timetables",{title:"",academic_year:0,term:"",class_id:0,branch_id:null,sessions:[]},[
      {label:"Publish exam timetable",path:"/school/exam-timetables/{id}/publish"},
      {label:"Create exam session",path:"/school/exam-sessions",body:json({timetable_id:0,subject_id:0,exam_date:"",starts_at:"",ends_at:"",venue:"",invigilators:[]})}
    ]),
    resource("curriculum","CBC Curriculum Nodes","/school/curriculum/nodes","/school/curriculum/nodes",{academic_year:0,grade:"",learning_area:"",strand:"",sub_strand:"",outcome_code:"",outcome:"",indicators:[]}),
    resource("rankings","Academic Rankings","/school/rankings"),
    resource("fees","Fees & Collections","/school/reconciliation","/school/fees/charges",{learner_id:0,academic_year:0,term:"",description:"",amount:"",due_date:"",reference:""},[
      {label:"Record fee payment",path:"/school/fees/payments",body:json({learner_id:0,amount:"",payment_date:"",method:"mpesa",reference:"",idempotency_key:""})},
      {label:"Allocate fee payment",path:"/school/fees/payments/{id}/allocate",body:json({allocations:[{charge_id:0,amount:""}]})},
      {label:"View learner fee statement",method:"GET",path:"/school/fees/learners/{id}/statement"}
    ]),
    resource("guardians","Guardian Links & Portal","/school/guardian/portal","/school/guardians/links",{guardian_user_id:0,learner_id:0,relationship:"",permissions:["academic","fees","attendance"]}),
    resource("teacher-portal","Teacher Portal","/school/teacher/portal"),
    resource("staff-portal","Staff & Administration Portal","/school/staff/portal","/school/staff/profiles",{user_id:0,staff_type:"teacher",employee_number:"",branch_id:null,class_ids:[],subject_ids:[]}),
    resource("reconciliation","School Reconciliation","/school/reconciliation"),
    resource("notifications","School Notifications","/school/dashboard","/school/notifications",{recipient_user_id:0,learner_id:null,channel:"in_app",title:"",message:""})
  ]},
  healthcare: { title:"Hospital Operations", description:"Branch-scoped hospital operations. Patient-linked records remain encrypted, access-controlled and audited by the healthcare API.", resources:[
    { ...resource("patients","Patient Directory","/healthcare/patients","/healthcare/patients",{branch_id:"",medical_record_number:"",profile:{full_name:"",date_of_birth:"",sex:"",phone:""}},[
      {label:"Read patient encounters",method:"GET",path:"/healthcare/patients/{id}/encounters",requiresReason:true},
      {label:"Create clinical encounter",path:"/healthcare/patients/{id}/encounters",body:json({encounter_type:"consultation",clinical_note:{}}),requiresReason:true},
      {label:"Schedule appointment",path:"/healthcare/patients/{id}/appointments",body:json({provider_user_id:0,starts_at:"",ends_at:""})},
      {label:"List patient invoices",method:"GET",path:"/healthcare/patients/{id}/invoices"},
      {label:"Create patient document",path:"/healthcare/patients/{id}/documents",body:json({document_type:"",title:"",content:"",classification:"internal"})}
    ]),requiresReason:true },
    branchResource("wards","Wards & Rooms","/healthcare/wards","/healthcare/wards",{branch_id:"",name:"",code:"",specialty:"general"},[
      {label:"List rooms in ward",method:"GET",path:"/healthcare/wards/{id}/rooms"},
      {label:"Create room in ward",path:"/healthcare/wards/{id}/rooms",body:json({name:"",code:"",room_type:"standard",floor:""})},
      {label:"Update ward",method:"PUT",path:"/healthcare/wards/{id}",body:json({name:"",specialty:""})}
    ]),
    branchResource("admissions","Inpatient Admissions","/healthcare/admissions?status=all","/healthcare/admissions",{patient_id:0,bed_id:0,admission_reason:"",diagnosis_code:"",idempotency_key:""},[
      {label:"Discharge patient",path:"/healthcare/admissions/{id}/discharge",body:json({discharge_summary:"",follow_up_instructions:""})},
      {label:"Transfer patient",path:"/healthcare/admissions/{id}/transfer",body:json({bed_id:0,reason:""})}
    ]),
    branchResource("beds","Beds & Availability","/healthcare/beds","",{},[
      {label:"Change bed status",path:"/healthcare/beds/{id}/status",body:json({status:"blocked",reason:""})}
    ]),
    branchResource("occupancy","Bed Occupancy","/healthcare/occupancy"),
    branchResource("dashboard","Hospital Dashboard","/healthcare/dashboard"),
    resource("privacy","Privacy & Access Monitor","/healthcare/privacy/monitor"),
    resource("access-roles","Healthcare Role Assignments","/healthcare/access/roles","/healthcare/access/roles",{user_id:0,role:"clinician",branch_id:null},[
      {label:"Revoke healthcare role",path:"/healthcare/access/roles/{id}/revoke"}
    ]),
    resource("audit","Healthcare Access Audit","/healthcare/audit"),
    resource("retention","Retention & Recovery Controls","/healthcare/privacy/monitor","",{},[
      {label:"Update retention policy",method:"PUT",path:"/healthcare/retention/policy",body:json({retention_days:0,reason:""})},
      {label:"Run recovery drill",path:"/healthcare/recovery/drills",body:json({reason:"",idempotency_key:""})}
    ])
  ]},
  pharmacy: { title:"Pharmacy Operations", description:"Medicine catalogue, batch inventory, prescription dispensing, returns and traceability with pharmacy-role enforcement.", resources:[
    resource("medicines","Medicine Catalogue","/pharmacy/medicines","/pharmacy/medicines",{sku:"",generic_name:"",brand_name:"",active_ingredient:"",strength:"",dosage_form:"",route:"",unit:"",sale_price:"",is_controlled:false},[
      {label:"Receive medicine batch",path:"/pharmacy/medicines/{id}/batches",body:json({branch_id:"",batch_number:"",expiry_date:"",received_quantity:"",unit_cost:"",selling_price:"",client_batch_id:""})}
    ]),
    resource("batches","Medicine Batches","/pharmacy/batches","",{},[
      {label:"Quarantine batch",path:"/pharmacy/batches/{id}/quarantine",body:json({reason:""})},
      {label:"Recall batch",path:"/pharmacy/batches/{id}/recall",body:json({reason:""})},
      {label:"Adjust batch quantity",path:"/pharmacy/batches/{id}/adjust",body:json({quantity_delta:"",reason:"",idempotency_key:""})}
    ]),
    resource("prescriptions","Prescriptions","/pharmacy/prescriptions","/pharmacy/prescriptions",{encounter_id:0,prescription_number:"",valid_until:"",idempotency_key:"",lines:[{medicine_id:0,dose:"",frequency:"",duration_days:0,quantity:"",refills_allowed:0}]},[
      {label:"Dispense prescription line",path:"/pharmacy/prescriptions/{id}/dispense",body:json({line_index:0,verifier_id:0,quantity:"",batch_id:null,idempotency_key:""})},
      {label:"Refill prescription",path:"/pharmacy/prescriptions/{id}/refill",body:json({line_index:0,quantity:"",verifier_id:0,idempotency_key:""})},
      {label:"Cancel prescription",path:"/pharmacy/prescriptions/{id}/cancel",body:json({reason:""})}
    ]),
    resource("stock-report","Pharmacy Stock & Expiry Report","/pharmacy/reports/stock"),
    resource("traceability","Pharmacy & Laboratory Traceability","/pharmacy-lab/traceability"),
    resource("replenishment","Pharmacy Replenishment","/pharmacy/reports/stock","/pharmacy/replenishment",{branch_id:"",lines:[]},[
      {label:"Convert replenishment request",path:"/pharmacy/replenishment/{id}/convert",body:json({supplier_id:0,notes:""})}
    ])
  ]},
  laboratory: { title:"Laboratory Operations", description:"Manage test catalogues, panels, orders, specimen custody, results, validation, delivery and critical alerts.", resources:[
    resource("tests","Test Catalogue","/lab/tests","/lab/tests",{code:"",name:"",specimen_type:"",unit:"",reference_range:"",critical_low:null,critical_high:null,turnaround_hours:24,price:"0"},[
      {label:"Update test",method:"PUT",path:"/lab/tests/{id}",body:json({name:"",specimen_type:"",unit:"",reference_range:"",price:"",turnaround_hours:24,critical_low:null,critical_high:null})},
      {label:"Deactivate test",path:"/lab/tests/{id}/deactivate",body:json({reason:""})}
    ]),
    resource("panels","Test Panels","/lab/panels","/lab/panels",{code:"",name:"",description:"",test_ids:[]}),
    resource("orders","Laboratory Orders","/lab/orders","/lab/orders",{encounter_id:0,test_ids:[],panel_id:null,client_order_id:""},[
      {label:"View order details and samples",method:"GET",path:"/lab/orders/{id}"},
      {label:"Start processing",path:"/lab/orders/{id}/start-processing",body:"{}"},
      {label:"Collect specimen",path:"/lab/orders/{id}/samples",body:json({accession_number:"",specimen_type:""})},
      {label:"Enter test results",path:"/lab/orders/{id}/results",body:json({results:[{test_id:0,result_value:"",result_notes:""}]})},
      {label:"Validate results",path:"/lab/orders/{id}/validate",body:json({decision:"approve",note:""})},
      {label:"Deliver results",path:"/lab/orders/{id}/deliver",body:json({channel:"portal",recipient:""})}
    ]),
    resource("critical-alerts","Critical Result Alerts","/lab/critical-alerts","",{},[
      {label:"Acknowledge critical alert",path:"/lab/critical-alerts/{id}/acknowledge",body:json({note:""})}
    ]),
    resource("operations","Laboratory Operations Report","/lab/reports/operations"),
    resource("pharmacy-lab-billing","Pharmacy & Lab Billing","/pharmacy-lab/traceability","/pharmacy-lab/billing",{source_type:"",source_id:0,payment_account_id:0,payment_date:"",reference:"",idempotency_key:""})
  ]},
  sacco: { title:"SACCO & Microfinance", description:"Tenant-scoped member onboarding, protected KYC, savings/share ledger, loan origination, guarantors, collateral, credit decisions and settlement verification.", resources:[
    resource("members","SACCO Members","/sacco/members","/sacco/members",{member_number:"",full_name:"",phone:"",email:null,branch_id:null,national_id:"",date_of_birth:"",postal_address:"",idempotency_key:""},[
      {label:"Read protected KYC details",method:"GET",path:"/sacco/members/{id}/kyc-details",requiresReason:true},
      {label:"Review KYC",path:"/sacco/members/{id}/kyc-review",body:json({decision:"verify",note:""})},
      {label:"View savings and shares balances",method:"GET",path:"/sacco/members/{id}/balances"},
      {label:"List member transactions",method:"GET",path:"/sacco/members/{id}/transactions"},
      {label:"Record deposit, withdrawal or share contribution",path:"/sacco/members/{id}/transactions",body:json({account_type:"savings",transaction_type:"deposit",amount:"",reference:"",idempotency_key:""})}
    ]),
    resource("loan-products","Loan Products","/sacco/loan-products","/sacco/loan-products",{code:"",name:"",branch_id:null,currency:"KES",minimum_principal:"",maximum_principal:"",annual_interest_rate_bps:0,minimum_term_months:1,maximum_term_months:1,minimum_guarantors:0,maximum_debt_service_ratio_bps:4000,requires_collateral:false}),
    resource("loan-applications","Loan Applications","/sacco/loan-applications","/sacco/loan-applications",{member_id:0,product_id:0,principal:"",term_months:1,purpose:"",monthly_net_income:"",monthly_existing_debt:"0",first_repayment_date:"",idempotency_key:""},[
      {label:"List guarantors",method:"GET",path:"/sacco/loan-applications/{id}/guarantors"},
      {label:"Add guarantor",path:"/sacco/loan-applications/{id}/guarantors",body:json({member_id:0,guaranteed_amount:""})},
      {label:"Record guarantor consent",path:"/sacco/loan-guarantors/{id}/consent",body:json({decision:"accept",consent_reference:"",note:""})},
      {label:"List collateral",method:"GET",path:"/sacco/loan-applications/{id}/collateral"},
      {label:"Add collateral",path:"/sacco/loan-applications/{id}/collateral",body:json({collateral_type:"",description:"",declared_value:"",document_reference:""})},
      {label:"Verify collateral",path:"/sacco/loan-collateral/{id}/verification",body:json({decision:"verify",note:""})},
      {label:"Assess credit application",path:"/sacco/loan-applications/{id}/assessment",body:json({note:""})},
      {label:"Approve or reject loan",path:"/sacco/loan-applications/{id}/decision",body:json({decision:"approve",note:""})},
      {label:"View repayment schedule",method:"GET",path:"/sacco/loan-applications/{id}/schedule"},
      {label:"View loan summary",method:"GET",path:"/sacco/loan-applications/{id}/summary"},
      {label:"Request loan disbursement",path:"/sacco/loan-applications/{id}/disbursements",body:json({amount:"",currency:"KES",channel:"bank_transfer",external_reference:"",value_date:"",request_note:"",idempotency_key:""})},
      {label:"List disbursements",method:"GET",path:"/sacco/loan-applications/{id}/disbursements"},
      {label:"Verify disbursement",path:"/sacco/loan-disbursements/{id}/verification",body:json({decision:"verify",note:""})},
      {label:"View loan balance",method:"GET",path:"/sacco/loan-applications/{id}/balance"},
      {label:"Record loan repayment",path:"/sacco/loan-applications/{id}/repayments",body:json({amount:"",currency:"KES",channel:"bank_transfer",external_reference:"",value_date:"",request_note:"",idempotency_key:""})},
      {label:"List repayments",method:"GET",path:"/sacco/loan-applications/{id}/repayments"},
      {label:"Verify repayment",path:"/sacco/loan-repayments/{id}/verification",body:json({decision:"verify",note:""})}
    ])
  ]},
  support: { title:"Support Centre", description:"Create and track support requests for your organization.", resources:[
    resource("tickets","Support Tickets","/support/tickets","/support/tickets",{subject:"Support request",category:"general",message:"Describe your issue in at least ten characters",contact_name:"Organization Contact",contact_email:"contact@example.com",contact_phone:""})
  ]}
};

export const Route = createFileRoute("/app/$module")({
  head: ({ params }) => pageHead({ title: "OneCore workspace module", description: "Authenticated OneCore business operations.", path: "/app/" + params.module, noindex: true }),
  component: ModulePage,
});

function rowsFrom(value: unknown): Record<string, unknown>[] {
  if (Array.isArray(value)) return value as Record<string, unknown>[];
  if (value && typeof value === "object") {
    const obj = value as Record<string, unknown>;
    for (const key of ["items","results","records","data","rows","entries"]) if (Array.isArray(obj[key])) return obj[key] as Record<string, unknown>[];
    return [obj];
  }
  return [];
}

function ModulePage() {
  const { module } = Route.useParams();
  const config = modules[module];
  const token = getAccessToken();
  const org = getActiveOrganizationId() ?? "";
  const qc = useQueryClient();
  const [selected, setSelected] = useState("");
  const [payload, setPayload] = useState(config?.resources[0]?.payload ?? "{}");
  const [targetId, setTargetId] = useState("");
  const [selectedAction, setSelectedAction] = useState(config?.resources[0]?.actions?.[0]?.label ?? "");
  const [actionPayload, setActionPayload] = useState(config?.resources[0]?.actions?.[0]?.body ?? "{}");
  const [file, setFile] = useState<File | null>(null);
  const [versionFile, setVersionFile] = useState<File | null>(null);
  const [versionTargetId, setVersionTargetId] = useState("");
  const [folderId, setFolderId] = useState("");
  const [classification, setClassification] = useState("internal");
  const [resultText, setResultText] = useState("");
  const [branchId, setBranchId] = useState("");
  const [auditReason, setAuditReason] = useState("");
  const [actionReason, setActionReason] = useState("");
  const current = config?.resources.find(x => x.id === (selected || config.resources[0]?.id)) ?? config?.resources[0];
  const branches = useQuery({ queryKey:["workspace-branches",org], queryFn:()=>apiRequest<{id:string;name:string;code?:string}[]>("/branches"), enabled:!!token&&!!org&&module==="healthcare", retry:false });
  const baseEndpoint = module === "documents" && current?.id === "files" ? "/files" + (folderId ? "?parent_id=" + encodeURIComponent(folderId) : "") : current ? (typeof current.endpoint === "function" ? current.endpoint(org) : current.endpoint) : "";
  const queryParams = new URLSearchParams();
  if (current?.branchScoped && branchId) queryParams.set("branch_id",branchId);
  if (current?.requiresReason && auditReason.trim()) queryParams.set("reason",auditReason.trim());
  const endpoint = baseEndpoint + (queryParams.size ? (baseEndpoint.includes("?")?"&":"?")+queryParams.toString() : "");
  const query = useQuery({
    queryKey: ["workspace-module", module, current?.id, org, folderId, branchId, auditReason],
    queryFn: () => apiRequest<unknown>(endpoint),
    enabled: !!token && !!current && !!org && (!current.branchScoped || !!branchId) && (!current.requiresReason || auditReason.trim().length >= 5),
    retry: false,
  });
  const rows = useMemo(() => rowsFrom(query.data), [query.data]);
  const columns = useMemo(() => rows.length ? Object.keys(rows[0]).filter(k => !["data","metadata"].includes(k)).slice(0,10) : [], [rows]);
  const actions = current?.actions ?? [];
  const action = actions.find(x => x.label === selectedAction) ?? actions[0];

  async function refresh() { await qc.invalidateQueries({queryKey:["workspace-module",module]}); }
  async function createRecord(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!current?.createPath) return;
    try {
      const body = JSON.parse(payload);
      if (module === "developer") body.organization_id = Number(org);
      const result = await apiRequest<unknown>(current.createPath,{method:"POST",body});
      setResultText(json(result)); toast.success("Saved to the OneCore database"); await refresh();
    } catch (error) { toast.error(error instanceof SyntaxError ? "The JSON payload is invalid" : describeApiError(error)); }
  }
  async function runAction(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!action || ((action.path.includes("{id}") || action.path.includes("{line_id}")) && !targetId.trim())) return;
    try {
      const ids = targetId.split(",").map(x=>x.trim());
      if (action.path.includes("{line_id}") && ids.length < 2) { toast.error("Enter statement ID and line ID separated by a comma"); return; }
      let path = action.path.replace("{id}",encodeURIComponent(ids[0] ?? "")).replace("{line_id}",encodeURIComponent(ids[1] ?? ""));
      if (action.requiresReason) {
        if (actionReason.trim().length < 5) { toast.error("Enter an audit/workflow reason of at least five characters."); return; }
        path += (path.includes("?")?"&":"?") + "reason=" + encodeURIComponent(actionReason.trim());
      }
      const body = action.body === undefined ? undefined : JSON.parse(actionPayload);
      const result = await apiRequest<unknown>(path,{method:action.method ?? "POST",...(body === undefined ? {} : {body})});
      setResultText(json(result)); toast.success("OneCore operation completed"); await refresh();
    } catch (error) { toast.error(error instanceof SyntaxError ? "The action JSON is invalid" : describeApiError(error)); }
  }
  async function uploadFile(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) return;
    try {
      const result = await apiUpload<unknown>("/files/upload" + (targetId.trim() ? "?parent_id="+encodeURIComponent(targetId.trim()) : ""),file,{classification});
      setResultText(json(result)); toast.success("File uploaded and scanned"); setFile(null); await refresh();
    } catch (error) { toast.error(describeApiError(error)); }
  }
  async function uploadVersion(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!versionFile || !versionTargetId.trim()) return;
    try { const result=await apiUpload<unknown>("/files/"+encodeURIComponent(versionTargetId.trim())+"/versions",versionFile); setResultText(json(result)); toast.success("New file version uploaded and scanned"); setVersionFile(null); await refresh(); }
    catch(error) { toast.error(describeApiError(error)); }
  }
  async function downloadFile() {
    if (!targetId.trim()) { toast.error("Enter the file ID first"); return; }
    try {
      const result=await apiRequest<{url:string}>("/files/"+encodeURIComponent(targetId.trim())+"/download");
      window.open(result.url,"_blank","noopener,noreferrer");
    } catch(error) { toast.error(describeApiError(error)); }
  }

  if (!config) return <SiteLayout><Section><EmptyNotice title="Module not found" body="Choose a module from your workspace." action={<Link to="/app" className="text-primary underline">Back to workspace</Link>} /></Section></SiteLayout>;
  return <SiteLayout>
    <PageHero eyebrow="Customer workspace" title={config.title} intro={config.description}>
      <Link to="/app" className="inline-flex items-center gap-2 text-sm font-semibold text-primary-foreground underline"><ArrowLeft className="size-4" /> Back to workspace</Link>
    </PageHero>
    <Section>
      {!token ? <EmptyNotice title="Sign in required" body="This module requires an authenticated OneCore account." action={<Link to="/login" className="text-primary underline">Sign in</Link>} /> :
      !org ? <EmptyNotice title="Select an organization" body="Choose an active organization in your workspace before using tenant-scoped services." action={<Link to="/app" className="text-primary underline">Open workspace</Link>} /> :
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card p-4">
          <div className="flex items-center gap-2 text-sm text-muted-foreground"><Database className="size-4" /> Live OneCore API · selected organization</div>
          <Button variant="outline" onClick={()=>query.refetch()} disabled={query.isFetching}><RefreshCw className={query.isFetching?"mr-2 size-4 animate-spin":"mr-2 size-4"}/> Refresh data</Button>
        </div>
        <div className="grid gap-5 lg:grid-cols-[240px_minmax(0,1fr)]">
          <nav aria-label="Module resources" className="space-y-1 rounded-xl border bg-card p-3">
            {config.resources.map(item=><button key={item.id} onClick={()=>{setSelected(item.id);setPayload(item.payload ?? "{}");setSelectedAction(item.actions?.[0]?.label ?? "");setActionPayload(item.actions?.[0]?.body ?? "{}");setResultText("");}} className={"w-full rounded-lg px-3 py-2 text-left text-sm "+((current?.id===item.id)?"bg-primary text-primary-foreground":"hover:bg-muted")}>{item.label}</button>)}
          </nav>
          <div className="min-w-0 space-y-5">
            {current?.branchScoped && <div className="rounded-xl border bg-card p-4"><label className="block text-sm font-medium">Active branch<select value={branchId} onChange={e=>setBranchId(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="">Select a branch to load records</option>{(branches.data??[]).map(b=><option key={b.id} value={b.id}>{b.name} {b.code?(`· ${b.code}`):""}</option>)}</select></label>{branches.isError&&<p role="alert" className="mt-2 text-xs text-destructive">{describeApiError(branches.error)}</p>}</div>}
            {current?.requiresReason && <div className="rounded-xl border bg-card p-4"><label className="block text-sm font-medium">Patient directory access reason<input value={auditReason} onChange={e=>setAuditReason(e.target.value)} minLength={5} placeholder="State the clinical or audit purpose" className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label></div>}
            <div className="rounded-xl border bg-card p-5">
              <div className="flex flex-wrap items-center justify-between gap-2"><div><h2 className="text-lg font-semibold">{current?.label}</h2><p className="mt-1 break-all text-xs text-muted-foreground">GET /api/v1{endpoint}</p></div><span className="rounded-full bg-muted px-3 py-1 text-xs">Live records</span></div>
              {query.isPending ? <p className="mt-5 text-sm text-muted-foreground">Loading live records…</p> :
               query.isError ? <div role="alert" className="mt-5 rounded-lg border border-destructive/30 p-4"><p className="font-semibold">The API request failed</p><p className="mt-2 text-sm text-muted-foreground">{describeApiError(query.error)}</p><p className="mt-2 text-xs text-muted-foreground">Check your organization role, module entitlement and API configuration. No sample records are substituted.</p></div> :
               rows.length===0 ? <p className="mt-5 rounded-lg bg-muted/40 p-5 text-sm text-muted-foreground">The OneCore API returned no records for this organization.</p> :
               <div className="mt-5 overflow-x-auto"><table className="w-full min-w-[620px] text-left text-sm"><thead className="bg-muted/60"><tr>{columns.map(col=><th key={col} className="px-3 py-3 font-semibold capitalize">{col.replaceAll("_"," ")}</th>)}</tr></thead><tbody>{rows.slice(0,250).map((row,i)=><tr key={String(row.id ?? i)} className="border-t">{columns.map(col=><td key={col} className="max-w-[260px] truncate px-3 py-3">{row[col]==null?"—":typeof row[col]==="object"?JSON.stringify(row[col]):String(row[col])}</td>)}</tr>)}</tbody></table></div>}
            </div>
            {current?.createPath && <div className="rounded-xl border bg-card p-5">
              <div className="flex items-center gap-2"><Plus className="size-5 text-primary"/><h3 className="font-semibold">Create record</h3></div>
              <p className="mt-1 text-xs text-muted-foreground">POST /api/v1{current.createPath} · The backend validates the request and applies tenant permissions.</p>
              <form onSubmit={createRecord} className="mt-4 space-y-3"><textarea aria-label="Create payload JSON" spellCheck={false} rows={10} value={payload} onChange={e=>setPayload(e.target.value)} className="w-full rounded-lg border bg-background p-3 font-mono text-xs"/><Button type="submit">Save record</Button></form>
            </div>}
            {actions.length>0 && <div className="rounded-xl border bg-card p-5">
              <div className="flex items-center gap-2"><Play className="size-5 text-primary"/><h3 className="font-semibold">Workflow actions</h3></div>
              <form onSubmit={runAction} className="mt-4 space-y-3">
                <label className="block text-sm">Action<select value={selectedAction || action?.label || ""} onChange={e=>{setSelectedAction(e.target.value);setActionPayload(actions.find(x=>x.label===e.target.value)?.body ?? "{}");}} className="mt-1 h-10 w-full rounded-md border bg-background px-3">{actions.map(x=><option key={x.label}>{x.label}</option>)}</select></label>
                <label className="block text-sm">Record ID<input required={!!action?.path.includes("{id}")} value={targetId} onChange={e=>setTargetId(e.target.value)} placeholder={action?.path.includes("{line_id}")?"Statement ID, line ID":action?.path.includes("{id}")?"Enter the record ID":"Not required for this action"} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
                {action?.requiresReason && <label className="block text-sm">Audit/workflow reason<input required minLength={5} value={actionReason} onChange={e=>setActionReason(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3" placeholder="Explain why this access or action is required"/></label>}{action?.body!==undefined && <label className="block text-sm">Request JSON<textarea rows={6} spellCheck={false} value={actionPayload} onChange={e=>setActionPayload(e.target.value)} className="mt-1 w-full rounded-lg border bg-background p-3 font-mono text-xs"/></label>}
                <Button type="submit">Run workflow action</Button>
              </form>
            </div>}
            {module==="documents" && current?.id==="files" && <div className="rounded-xl border bg-card p-5"><h3 className="font-semibold">Folder navigation</h3><div className="mt-3 flex gap-2"><input value={folderId} onChange={e=>setFolderId(e.target.value)} placeholder="Folder ID (blank for root)" className="h-10 min-w-0 flex-1 rounded-md border bg-background px-3"/><Button variant="outline" onClick={()=>query.refetch()}>Open folder</Button></div></div>}
            {module==="documents" && <div className="rounded-xl border bg-card p-5">
              <div className="flex items-center gap-2"><Upload className="size-5 text-primary"/><h3 className="font-semibold">Upload a private document</h3></div>
              <p className="mt-1 text-xs text-muted-foreground">Uploads are rejected unless private object storage and the malware scanner are configured on the backend.</p>
              <form onSubmit={uploadFile} className="mt-4 space-y-3"><input required type="file" onChange={e=>setFile(e.target.files?.[0] ?? null)} className="block w-full text-sm"/><label className="block text-sm">Classification<select value={classification} onChange={e=>setClassification(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="internal">Internal</option><option value="confidential">Confidential</option><option value="restricted">Restricted</option></select></label><label className="block text-sm">Parent folder ID (optional)<input value={targetId} onChange={e=>setTargetId(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label><Button type="submit" disabled={!file}><Upload className="mr-2 size-4"/> Upload and scan</Button></form>
              <Button variant="outline" className="mt-3" onClick={downloadFile}><Download className="mr-2 size-4"/> Download by file ID</Button>
              <form onSubmit={uploadVersion} className="mt-5 space-y-3 border-t pt-4"><h3 className="font-semibold">Upload a new version</h3><label className="block text-sm">Existing file ID<input required value={versionTargetId} onChange={e=>setVersionTargetId(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label><input required type="file" onChange={e=>setVersionFile(e.target.files?.[0] ?? null)} className="block w-full text-sm"/><Button type="submit" disabled={!versionFile}><Upload className="mr-2 size-4"/> Upload new version</Button></form>
            </div>}
            {module==="developer" && <div className="rounded-xl border bg-card p-5"><div className="flex items-center gap-2"><KeyRound className="size-5 text-primary"/><h3 className="font-semibold">API credential security</h3></div><p className="mt-2 text-sm text-muted-foreground">Production keys require organization-admin privileges. The secret is returned once by the API and stored only as a hash. Copy the secret from the result immediately and store it in your server-side secret manager, never in browser code.</p></div>}
            {module==="customer-admin" && <div className="rounded-xl border bg-card p-5"><div className="flex items-center gap-2"><Users className="size-5 text-primary"/><h3 className="font-semibold">Access administration</h3></div><p className="mt-2 text-sm text-muted-foreground">Only organization administrators can change member roles, branch scopes and invitations. The backend prevents removing the last active organization administrator.</p></div>}
            {resultText && <div className="rounded-xl border bg-card p-5"><div className="flex items-center gap-2"><FileText className="size-4 text-primary"/><h3 className="font-semibold">API response</h3></div><pre className="mt-3 max-h-80 overflow-auto rounded-lg bg-muted p-3 text-xs">{resultText}</pre><Button variant="outline" size="sm" className="mt-3" onClick={()=>{navigator.clipboard.writeText(resultText);toast.success("Response copied");}}>Copy response</Button></div>}
            <p className="flex items-center gap-2 text-xs text-muted-foreground"><ShieldCheck className="size-4"/> Tenant access, permissions, approvals and audit logging are enforced by the OneCore backend.</p>
          </div>
        </div>
      </div>}
    </Section>
  </SiteLayout>;
}
