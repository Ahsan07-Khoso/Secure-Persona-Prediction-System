"""
Starter recommendations for the default persona keys produced by training (k = 3).
Editable in the admin. Keys with no matching persona are simply never shown.
"""
DEFAULT_RECOMMENDATIONS = [
    ("low_spender", 10, "Offer entry-level bundles", "Price-sensitive customers respond to small bundles and clear value messaging."),
    ("low_spender", 20, "Use discount-led campaigns sparingly", "Targeted, time-limited discounts can raise activity without training customers to wait for sales."),
    ("moderate_spender", 10, "Recommend complementary products", "Cross-selling items related to past purchases can raise basket size."),
    ("moderate_spender", 20, "Invite to a loyalty programme", "Points or tiers reward repeat purchases and encourage steady activity."),
    ("high_spender", 10, "Provide premium service", "Priority support and early access help retain the most valuable customers."),
    ("high_spender", 20, "Personalise communication", "Tailored offers based on purchase history suit customers who already buy often."),
]
