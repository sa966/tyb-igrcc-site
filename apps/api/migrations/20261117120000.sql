-- The yearly subscription gets its own payment type, so it can have its own split
-- (a different bank account from the joining fee). Until a split is set up for it,
-- the app keeps using the membership split.
INSERT INTO payment_types (id, name, code, description, is_active)
VALUES ('550e8400-e29b-41d4-a716-446655440258', 'Annual Subscription', 'annual_subscription',
        'Yearly membership subscription', true)
ON CONFLICT DO NOTHING;
