# ConstructFlow Contracting

**Integrated Construction Control for Odoo 19**

Complete construction project management with Egyptian contracting flow compliance.

## Features

### Project Management
- Construction projects with client, consultant, contract value
- Retention percentage, advance payment, warranty period
- Project state workflow: Draft → Active → Completed → Closed
- Multi-company support with record rules

### BOQ (Bill of Quantities)
- Hierarchical BOQ lines with parent/child sections
- Budget control (no-control / warning-only / block-over-budget / manager-approval)
- Excel import wizard (requires `openpyxl`)
- Committed cost tracking from purchase orders and subcontracts
- Actual cost aggregation from vendor bills and journal entries
- Cost variance and remaining budget analysis

### Client Certificates
- Progress billing with percentage-of-completion operational and financial metrics
- Automatic retention record creation on approval
- Advance payment recovery tracking
- Client invoice creation from certificates
- Payment state synchronization (invoiced → paid)

### Subcontract Management
- Subcontract agreements with BOQ-linked lines
- Progress certificates with quantity tracking
- Retention and advance deduction calculation
- Automatic vendor bill creation from certificates
- Cannot-certify-beyond-contract validation

### Materials
- Material Requests: site requisition → approval → stock transfer
- Material Issues: consumption through standard stock valuation and analytic integration

### Site Operations
- Site custody/advances with settlement workflow
- Daily labor and equipment logs
- Cost codes (CBS) with default accounts

### Financial
- Guarantee checks management
- Project dashboard with real-time metrics
- Self-contained: depends only on standard Odoo apps (Project, Accounting, Inventory, Purchase)

### Compatibility Notes
- `project.project` is the single operational source of truth for construction projects.
- Legacy contract and flow-auditor models remain available for API/data compatibility,
  but their duplicate menus are hidden from normal navigation.
- Existing construction projects receive a canonical project stock location during
  the `19.0.1.2.0` upgrade; new sites default to that location.

## Installation

1. Install the Python dependency on the Odoo server: `pip install openpyxl`
2. Copy the module directory to an addons path or install it through Odoo Apps
3. Update the Apps list and install **ConstructFlow Contracting**

The module is intended for Odoo.sh and on-premise deployments. Odoo Online does
not support third-party modules containing Python code.

## Languages

- English source language
- Complete Arabic translation catalog for module menus, fields, workflow states,
  validation messages and reports

## Configuration

1. Go to **Settings → Users** and assign construction groups:
   - Construction User
   - Site Engineer
   - Accountant
   - Project Manager
   - Manager
   - CFO

2. Configure **Cost Codes** with default expense accounts

3. Configure **Site Custody** settings in company settings

## Workflow

```
Project → BOQ Lines → 
  ├── Material Request → Stock Transfer
  ├── Material Issue → Journal Entry (cost recorded)
  ├── Subcontract → Certificate → Vendor Bill
  └── Client Certificate → Client Invoice → Payment
```

## Security Groups

| Group | Permissions |
|-------|------------|
| User | View + create drafts; cannot force protected workflow states |
| Site Engineer | Material requests, custody, quantities, material issue confirmation |
| Accountant | Financial review, vendor bills, settlements |
| Project Manager | Material, custody and subcontract approvals |
| Manager | Approve over-budget, variation orders and subcontract certificates |
| CFO | Full access + configuration |

## License

OPL-1 (Odoo Proprietary License v1.0)

## Author

**Flous Flow / Mohamed Gamal**

## Support

For support, bug reports, or feature requests, contact the author.
