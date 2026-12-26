# Pricing rules

These rules are in `pricing/engine.py`. Rates, products and supplier costs come from `config/business.json`, so another business can use its own. Set `BUSINESS_CONFIG` to use a different file.

| Step | Rule |
|---|---|
| 1. Supplier VAT | If the business is not VAT registered, VAT is added to costs entered ex-VAT, because it cannot be reclaimed. Costs marked "as paid" are left alone. |
| 2. Waste | A percentage of pipework, electrical materials, condensate, mounting and trunking. Consumables are excluded. |
| 3. Labour | Engineers x hours each x hourly rate |
| 4. Markup | Set separately for equipment, materials (including waste), subcontractors, labour and travel |
| 5. Contingency | A percentage added to both total cost and total selling price |
| 6. Customer VAT | Added to the subtotal. A business that is not VAT registered cannot charge it. |
| 7. Rounding | Only at the end, to the nearest penny |

## Where equipment prices come from

Only from the supplier list in the settings file. Neither the AI nor the person using the tool can type one in. Every system on the list has both an indoor and an outdoor unit, so a quote cannot leave one out. Each room is priced with its own materials and labour.

## When it refuses to price

- Any cost line is missing. Zero must be entered on purpose.
- An amount is negative, blank or not a number.
- Equipment or labour is zero.
- There is a cost line it does not recognise, such as a discount.

## When it prices but asks for review

- The electrician cost is zero.
- A material cost is a round-sum allowance instead of being built up from parts.
