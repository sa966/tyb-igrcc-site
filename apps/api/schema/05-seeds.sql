-- ==============================================
-- ENVIRONMENT-AWARE SEEDING
-- Seeds are conditionally executed based on app.env setting
-- Use: make seed env=local|dev|staging|prod
-- ==============================================

-- ==============================================
-- COMMON SEEDS (All Environments)
-- ==============================================

-- Features
INSERT INTO features (id, name, description, category, is_active) VALUES
('550e8400-e29b-41d4-a716-446655440001', 'Driving Range', 'Practice area for driving and long shots', 'practice', true),
('550e8400-e29b-41d4-a716-446655440002', 'Putting Green', 'Practice area for putting', 'practice', true),
('550e8400-e29b-41d4-a716-446655440003', 'Chipping Area', 'Practice area for short game shots', 'practice', true),
('550e8400-e29b-41d4-a716-446655440004', 'Sand Bunker', 'Practice bunker for sand shots', 'practice', true),
('550e8400-e29b-41d4-a716-446655440005', 'Pro Shop', 'Golf equipment and apparel store', 'facilities', true),
('550e8400-e29b-41d4-a716-446655440006', 'Clubhouse', 'Main facility building', 'facilities', true),
('550e8400-e29b-41d4-a716-446655440007', 'Restaurant', 'Dining facility', 'facilities', true),
('550e8400-e29b-41d4-a716-446655440008', 'Locker Room', 'Changing and storage facilities', 'facilities', true),
('550e8400-e29b-41d4-a716-446655440009', 'Golf Cart Rental', 'Cart rental service', 'services', true),
('550e8400-e29b-41d4-a716-446655440010', 'Caddie Service', 'Professional caddie service', 'services', true),
('550e8400-e29b-41d4-a716-446655440011', 'Golf Lessons', 'Professional instruction', 'services', true),
('550e8400-e29b-41d4-a716-446655440012', 'Club Fitting', 'Custom club fitting service', 'services', true),
('550e8400-e29b-41d4-a716-446655440013', 'Spa Services', 'Relaxation and wellness services', 'premium', true),
('550e8400-e29b-41d4-a716-446655440014', 'Private Dining', 'Exclusive dining areas', 'premium', true),
('550e8400-e29b-41d4-a716-446655440015', 'Concierge Service', 'Personal assistance service', 'premium', true) ON CONFLICT DO NOTHING;

        -- Amenities
INSERT INTO amenities (id, name, description, category, is_active) VALUES
('550e8400-e29b-41d4-a716-446655440016', 'Parking', 'Vehicle parking facilities', 'facilities', true),
('550e8400-e29b-41d4-a716-446655440017', 'Restrooms', 'Public restroom facilities', 'facilities', true),
('550e8400-e29b-41d4-a716-446655440018', 'WiFi', 'Wireless internet access', 'facilities', true),
('550e8400-e29b-41d4-a716-446655440019', 'Air Conditioning', 'Climate control', 'facilities', true),
('550e8400-e29b-41d4-a716-446655440020', 'Bar', 'Beverage service', 'facilities', true),
('550e8400-e29b-41d4-a716-446655440021', 'Snack Bar', 'Light food service', 'facilities', true),
('550e8400-e29b-41d4-a716-446655440022', 'ATM', 'Automated teller machine', 'services', true),
('550e8400-e29b-41d4-a716-446655440023', 'First Aid', 'Medical assistance', 'services', true),
('550e8400-e29b-41d4-a716-446655440024', 'Security', 'Security services', 'services', true),
('550e8400-e29b-41d4-a716-446655440025', 'Valet Parking', 'Valet parking service', 'premium', true),
('550e8400-e29b-41d4-a716-446655440026', 'Butler Service', 'Personal butler service', 'premium', true),
('550e8400-e29b-41d4-a716-446655440027', 'Helicopter Pad', 'Private helicopter access', 'premium', true) ON CONFLICT DO NOTHING;

        -- Payment Gateways
INSERT INTO payment_gateways (id, name, description, is_active) VALUES
('550e8400-e29b-41d4-a716-446655440028', 'Paystack', 'Nigerian payment gateway', true),
('550e8400-e29b-41d4-a716-446655440029', 'Flutterwave', 'African payment gateway', true),
('550e8400-e29b-41d4-a716-446655440030', 'Stripe', 'International payment gateway', true),
('550e8400-e29b-41d4-a716-446655440031', 'PayPal', 'Global payment platform', true),
('550e8400-e29b-41d4-a716-446655440032', 'Bank Transfer', 'Direct bank transfer', true) ON CONFLICT DO NOTHING;

-- Payment Types
INSERT INTO payment_types (id, name, code, description, is_active) VALUES
('550e8400-e29b-41d4-a716-446655440250', 'Tee Time Booking', 'tee_time', 'Payment for tee time bookings', true),
('550e8400-e29b-41d4-a716-446655440251', 'Membership', 'membership', 'Payment for membership subscriptions', true),
('550e8400-e29b-41d4-a716-446655440252', 'Tournament Entry', 'tournament', 'Payment for tournament entry fees', true),
('550e8400-e29b-41d4-a716-446655440253', 'Donation', 'donation', 'Donation payments', true),
('550e8400-e29b-41d4-a716-446655440254', 'Manual Payment', 'manual', 'Manually recorded payments', true),
('550e8400-e29b-41d4-a716-446655440255', 'General Payment', 'general', 'General purpose payments', true),
('550e8400-e29b-41d4-a716-446655440256', 'Green Fee', 'green_fee', 'Payment for guest green fees', true),
('550e8400-e29b-41d4-a716-446655440257', 'Wallet Top-up', 'wallet_topup', 'Funding a golfer''s TYB wallet balance', true),
('550e8400-e29b-41d4-a716-446655440258', 'Annual Subscription', 'annual_subscription', 'Yearly membership subscription', true) ON CONFLICT DO NOTHING;

-- Game Formats
INSERT INTO game_formats (name, description, format_type, max_players, scoring_type, handicapping, is_active, rules)
VALUES
('Stroke Play', 'Lowest total strokes wins over 9/18 holes', 'individual', 1, 'stroke', true, true, '{"summary":"Individual total strokes","notes":"Use net or gross per competition"}'),
('Stableford', 'Points awarded by relation to par; highest points wins', 'individual', 1, 'stableford', true, true, '{"points":{"double_bogey_or_worse":0,"bogey":1,"par":2,"birdie":3,"eagle":4,"albatross":5}}'),
('Match Play', 'Head-to-head by holes won; most holes up wins', 'individual', 1, 'match', true, true, '{"summary":"Hole-by-hole competition"}'),
('Foursomes (Alternate Shot)', 'Two-player team playing one ball, alternate shots', 'pair', 2, 'stroke', true, true, '{"summary":"Alternate shot pairs"}'),
('Fourball (Better Ball)', 'Two-player team; best score on each hole counts', 'pair', 2, 'stroke', true, true, '{"summary":"Better ball of partners"}'),
('Best Ball (Team)', 'Best score among team members on each hole', 'team', 4, 'stroke', true, true, '{"summary":"Team best ball"}'),
('Scramble', 'Each player tees off, best shot selected; repeat until holed', 'team', 4, 'stroke', false, true, '{"summary":"Select best shot each stroke"}'),
('Chapman (Pinehurst)', 'Both tee off, play partner''s ball for 2nd, select one, alternate in', 'pair', 2, 'stroke', true, true, '{"summary":"Pinehurst/Chapman format"}'),
('Shamble', 'All tee off, pick best drive; play own ball into hole', 'team', 4, 'stroke', true, true, '{"summary":"Best drive then individual stroke"}')
ON CONFLICT (name) DO NOTHING;

-- Achievements (Lookup Table - All Environments)
INSERT INTO achievements (key, name, description, icon_name, category) VALUES
('first_round', 'First Tee', 'Complete your first round', 'Flag', 'milestone'),
('hole_in_one', 'Hole in One', 'Ace a hole in a single stroke', 'Target', 'skill'),
('eagle_eye', 'Eagle Eye', 'Score your first eagle', 'Eye', 'skill'),
('birdie_streak', 'On Fire', 'Card 3 or more birdies in a row', 'Flame', 'skill'),
('rounds_10', 'Regular', 'Complete 10 rounds', 'CalendarCheck', 'milestone'),
('rounds_50', 'Half Century', 'Complete 50 rounds', 'Award', 'milestone'),
('personal_best', 'Personal Best', 'Beat your all-time best score', 'TrendingUp', 'skill'),
('under_par', 'Under Par', 'Finish a round under par', 'Trophy', 'skill')
ON CONFLICT (key) DO NOTHING;

-- Membership Plans (Lookup Table - All Environments)
INSERT INTO membership_plans (id, membership_type, plan_name, duration_months, description, base_price, recurring_fee, discount_percentage, final_price, benefits, restrictions, is_active) VALUES
('550e8400-e29b-41d4-a716-446655440221', 'individual', 'Individual Female Membership', 12, 'Annual membership for individual female members', 800000.00, 70000.00, 0.00, 800000.00, '{}', '{}', true),
('550e8400-e29b-41d4-a716-446655440222', 'individual', 'Individual Male Membership', 12, 'Annual membership for individual male members', 1000000.00, 70000.00, 0.00, 1000000.00, '{}', '{}', true),
('550e8400-e29b-41d4-a716-446655440223', 'family', 'Family Membership', 12, 'Family membership for up to 4 people', 1500000.00, 70000.00, 0.00, 1500000.00, '{}', '{}', true),
('550e8400-e29b-41d4-a716-446655440224', 'corporate', 'Corporate Membership', 12, 'Corporate membership for up to 15 people', 7000000.00, 70000.00, 0.00, 7000000.00, '{}', '{}', true),
('550e8400-e29b-41d4-a716-446655440229', 'junior', 'Junior Membership', 12, 'Junior membership for members 18 years and below', 100000.00, 70000.00, 0.00, 100000.00, '{}', '{}', true) ON CONFLICT (id) DO UPDATE SET recurring_fee = EXCLUDED.recurring_fee;

-- Holes (Standard 18-hole golf course)
INSERT INTO holes (id, name, hole_number, par, stroke_index, description, is_active) VALUES
('550e8400-e29b-41d4-a716-446655440051', 'Hole 1', 1, 4, 2, 'Opening hole with water hazard on the right', true),
('550e8400-e29b-41d4-a716-446655440052', 'Hole 2', 2, 3, 9, 'Short par 3 over water', true),
('550e8400-e29b-41d4-a716-446655440053', 'Hole 3', 3, 5, 11, 'Long par 5 with dogleg left', true),
('550e8400-e29b-41d4-a716-446655440054', 'Hole 4', 4, 4, 8, 'Narrow fairway with bunkers', true),
('550e8400-e29b-41d4-a716-446655440055', 'Hole 5', 5, 5, 16, 'Signature hole with island green', true),
('550e8400-e29b-41d4-a716-446655440056', 'Hole 6', 6, 3, 4, 'Elevated tee with ocean view', true),
('550e8400-e29b-41d4-a716-446655440057', 'Hole 7', 7, 4, 6, 'Dogleg right with water hazard', true),
('550e8400-e29b-41d4-a716-446655440058', 'Hole 8', 8, 4, 12, 'Risk-reward hole', true),
('550e8400-e29b-41d4-a716-446655440059', 'Hole 9', 9, 4, 15, 'Finishing hole with clubhouse view', true),
('550e8400-e29b-41d4-a716-446655440060', 'Hole 10', 10, 4, 1, 'Back nine starts with long par 4', true),
('550e8400-e29b-41d4-a716-446655440061', 'Hole 11', 11, 3, 3, 'Challenging par 3 with deep bunkers', true),
('550e8400-e29b-41d4-a716-446655440062', 'Hole 12', 12, 4, 14, 'Longest hole on the course', true),
('550e8400-e29b-41d4-a716-446655440063', 'Hole 13', 13, 4, 5, 'Short par 4 with tricky green', true),
('550e8400-e29b-41d4-a716-446655440064', 'Hole 14', 14, 5, 17, 'Hole with multiple tee options', true),
('550e8400-e29b-41d4-a716-446655440065', 'Hole 15', 15, 4, 7, 'Straight hole with water on left', true),
('550e8400-e29b-41d4-a716-446655440066', 'Hole 16', 16, 5, 18, 'Reachable par 5 with narrow landing', true),
('550e8400-e29b-41d4-a716-446655440067', 'Hole 17', 17, 3, 10, 'Penultimate hole with island green', true),
('550e8400-e29b-41d4-a716-446655440068', 'Hole 18', 18, 4, 13, 'Championship finishing hole', true) ON CONFLICT DO NOTHING;

-- Tee Boxes
INSERT INTO tee_boxes (id, name, color, meters_total, is_default, is_active) VALUES
('550e8400-e29b-41d4-a716-446655440070', 'Gents', 'Yellow', 5495, true, true),
('550e8400-e29b-41d4-a716-446655440071', 'Ladies', 'Red', 4899, false, true) ON CONFLICT DO NOTHING;

-- Tee Box Holes (Meters for club scorecard)
INSERT INTO tee_box_holes (id, tee_box_id, hole_id, meters) VALUES
-- Gents Tees
('550e8400-e29b-41d4-a716-446655440073', '550e8400-e29b-41d4-a716-446655440070', '550e8400-e29b-41d4-a716-446655440051', 340),
('550e8400-e29b-41d4-a716-446655440074', '550e8400-e29b-41d4-a716-446655440070', '550e8400-e29b-41d4-a716-446655440052', 102),
('550e8400-e29b-41d4-a716-446655440075', '550e8400-e29b-41d4-a716-446655440070', '550e8400-e29b-41d4-a716-446655440053', 397),
('550e8400-e29b-41d4-a716-446655440076', '550e8400-e29b-41d4-a716-446655440070', '550e8400-e29b-41d4-a716-446655440054', 349),
('550e8400-e29b-41d4-a716-446655440077', '550e8400-e29b-41d4-a716-446655440070', '550e8400-e29b-41d4-a716-446655440055', 408),
('550e8400-e29b-41d4-a716-446655440078', '550e8400-e29b-41d4-a716-446655440070', '550e8400-e29b-41d4-a716-446655440056', 191),
('550e8400-e29b-41d4-a716-446655440079', '550e8400-e29b-41d4-a716-446655440070', '550e8400-e29b-41d4-a716-446655440057', 360),
('550e8400-e29b-41d4-a716-446655440080', '550e8400-e29b-41d4-a716-446655440070', '550e8400-e29b-41d4-a716-446655440058', 239),
('550e8400-e29b-41d4-a716-446655440081', '550e8400-e29b-41d4-a716-446655440070', '550e8400-e29b-41d4-a716-446655440059', 253),
('550e8400-e29b-41d4-a716-446655440082', '550e8400-e29b-41d4-a716-446655440070', '550e8400-e29b-41d4-a716-446655440060', 358),
('550e8400-e29b-41d4-a716-446655440083', '550e8400-e29b-41d4-a716-446655440070', '550e8400-e29b-41d4-a716-446655440061', 179),
('550e8400-e29b-41d4-a716-446655440084', '550e8400-e29b-41d4-a716-446655440070', '550e8400-e29b-41d4-a716-446655440062', 287),
('550e8400-e29b-41d4-a716-446655440085', '550e8400-e29b-41d4-a716-446655440070', '550e8400-e29b-41d4-a716-446655440063', 389),
('550e8400-e29b-41d4-a716-446655440086', '550e8400-e29b-41d4-a716-446655440070', '550e8400-e29b-41d4-a716-446655440064', 438),
('550e8400-e29b-41d4-a716-446655440087', '550e8400-e29b-41d4-a716-446655440070', '550e8400-e29b-41d4-a716-446655440065', 392),
('550e8400-e29b-41d4-a716-446655440088', '550e8400-e29b-41d4-a716-446655440070', '550e8400-e29b-41d4-a716-446655440066', 432),
('550e8400-e29b-41d4-a716-446655440089', '550e8400-e29b-41d4-a716-446655440070', '550e8400-e29b-41d4-a716-446655440067', 146),
('550e8400-e29b-41d4-a716-446655440090', '550e8400-e29b-41d4-a716-446655440070', '550e8400-e29b-41d4-a716-446655440068', 235),
-- Ladies Tees
('550e8400-e29b-41d4-a716-446655440091', '550e8400-e29b-41d4-a716-446655440071', '550e8400-e29b-41d4-a716-446655440051', 292),
('550e8400-e29b-41d4-a716-446655440092', '550e8400-e29b-41d4-a716-446655440071', '550e8400-e29b-41d4-a716-446655440052', 100),
('550e8400-e29b-41d4-a716-446655440093', '550e8400-e29b-41d4-a716-446655440071', '550e8400-e29b-41d4-a716-446655440053', 346),
('550e8400-e29b-41d4-a716-446655440094', '550e8400-e29b-41d4-a716-446655440071', '550e8400-e29b-41d4-a716-446655440054', 266),
('550e8400-e29b-41d4-a716-446655440095', '550e8400-e29b-41d4-a716-446655440071', '550e8400-e29b-41d4-a716-446655440055', 333),
('550e8400-e29b-41d4-a716-446655440096', '550e8400-e29b-41d4-a716-446655440071', '550e8400-e29b-41d4-a716-446655440056', 190),
('550e8400-e29b-41d4-a716-446655440097', '550e8400-e29b-41d4-a716-446655440071', '550e8400-e29b-41d4-a716-446655440057', 315),
('550e8400-e29b-41d4-a716-446655440098', '550e8400-e29b-41d4-a716-446655440071', '550e8400-e29b-41d4-a716-446655440058', 197),
('550e8400-e29b-41d4-a716-446655440099', '550e8400-e29b-41d4-a716-446655440071', '550e8400-e29b-41d4-a716-446655440059', 193),
('550e8400-e29b-41d4-a716-446655440100', '550e8400-e29b-41d4-a716-446655440071', '550e8400-e29b-41d4-a716-446655440060', 350),
('550e8400-e29b-41d4-a716-446655440101', '550e8400-e29b-41d4-a716-446655440071', '550e8400-e29b-41d4-a716-446655440061', 143),
('550e8400-e29b-41d4-a716-446655440102', '550e8400-e29b-41d4-a716-446655440071', '550e8400-e29b-41d4-a716-446655440062', 275),
('550e8400-e29b-41d4-a716-446655440103', '550e8400-e29b-41d4-a716-446655440071', '550e8400-e29b-41d4-a716-446655440063', 378),
('550e8400-e29b-41d4-a716-446655440104', '550e8400-e29b-41d4-a716-446655440071', '550e8400-e29b-41d4-a716-446655440064', 428),
('550e8400-e29b-41d4-a716-446655440105', '550e8400-e29b-41d4-a716-446655440071', '550e8400-e29b-41d4-a716-446655440065', 375),
('550e8400-e29b-41d4-a716-446655440106', '550e8400-e29b-41d4-a716-446655440071', '550e8400-e29b-41d4-a716-446655440066', 392),
('550e8400-e29b-41d4-a716-446655440107', '550e8400-e29b-41d4-a716-446655440071', '550e8400-e29b-41d4-a716-446655440067', 140),
('550e8400-e29b-41d4-a716-446655440108', '550e8400-e29b-41d4-a716-446655440071', '550e8400-e29b-41d4-a716-446655440068', 186) ON CONFLICT DO NOTHING;

-- Scorecards (Based on actual scorecard data from images)
INSERT INTO scorecards (id, name, description, hole_type, hole_count, is_default, is_active) VALUES
('550e8400-e29b-41d4-a716-446655440100', 'Championship Course - Full 18', 'Standard 18-hole championship course scorecard', 'full_18', 18, true, true),
('550e8400-e29b-41d4-a716-446655440101', 'Championship Course - Front 9', 'Front 9 holes scorecard', 'front_9', 9, false, true),
('550e8400-e29b-41d4-a716-446655440102', 'Championship Course - Back 9', 'Back 9 holes scorecard', 'back_9', 9, false, true) ON CONFLICT DO NOTHING;

INSERT INTO scorecard_holes (id, scorecard_id, hole_id) VALUES
-- Front 9
('550e8400-e29b-41d4-a716-446655440200', '550e8400-e29b-41d4-a716-446655440100', '550e8400-e29b-41d4-a716-446655440051'),
('550e8400-e29b-41d4-a716-446655440201', '550e8400-e29b-41d4-a716-446655440100', '550e8400-e29b-41d4-a716-446655440052'),
('550e8400-e29b-41d4-a716-446655440202', '550e8400-e29b-41d4-a716-446655440100', '550e8400-e29b-41d4-a716-446655440053'),
('550e8400-e29b-41d4-a716-446655440203', '550e8400-e29b-41d4-a716-446655440100', '550e8400-e29b-41d4-a716-446655440054'),
('550e8400-e29b-41d4-a716-446655440204', '550e8400-e29b-41d4-a716-446655440100', '550e8400-e29b-41d4-a716-446655440055'),
('550e8400-e29b-41d4-a716-446655440205', '550e8400-e29b-41d4-a716-446655440100', '550e8400-e29b-41d4-a716-446655440056'),
('550e8400-e29b-41d4-a716-446655440206', '550e8400-e29b-41d4-a716-446655440100', '550e8400-e29b-41d4-a716-446655440057'),
('550e8400-e29b-41d4-a716-446655440207', '550e8400-e29b-41d4-a716-446655440100', '550e8400-e29b-41d4-a716-446655440058'),
('550e8400-e29b-41d4-a716-446655440208', '550e8400-e29b-41d4-a716-446655440100', '550e8400-e29b-41d4-a716-446655440059'),
-- Back 9
('550e8400-e29b-41d4-a716-446655440209', '550e8400-e29b-41d4-a716-446655440100', '550e8400-e29b-41d4-a716-446655440060'),
('550e8400-e29b-41d4-a716-446655440210', '550e8400-e29b-41d4-a716-446655440100', '550e8400-e29b-41d4-a716-446655440061'),
('550e8400-e29b-41d4-a716-446655440211', '550e8400-e29b-41d4-a716-446655440100', '550e8400-e29b-41d4-a716-446655440062'),
('550e8400-e29b-41d4-a716-446655440212', '550e8400-e29b-41d4-a716-446655440100', '550e8400-e29b-41d4-a716-446655440063'),
('550e8400-e29b-41d4-a716-446655440213', '550e8400-e29b-41d4-a716-446655440100', '550e8400-e29b-41d4-a716-446655440064'),
('550e8400-e29b-41d4-a716-446655440214', '550e8400-e29b-41d4-a716-446655440100', '550e8400-e29b-41d4-a716-446655440065'),
('550e8400-e29b-41d4-a716-446655440215', '550e8400-e29b-41d4-a716-446655440100', '550e8400-e29b-41d4-a716-446655440066'),
('550e8400-e29b-41d4-a716-446655440216', '550e8400-e29b-41d4-a716-446655440100', '550e8400-e29b-41d4-a716-446655440067'),
('550e8400-e29b-41d4-a716-446655440217', '550e8400-e29b-41d4-a716-446655440100', '550e8400-e29b-41d4-a716-446655440068') ON CONFLICT DO NOTHING;

INSERT INTO scorecard_holes (id, scorecard_id, hole_id) VALUES
('550e8400-e29b-41d4-a716-446655440300', '550e8400-e29b-41d4-a716-446655440101', '550e8400-e29b-41d4-a716-446655440051'),
('550e8400-e29b-41d4-a716-446655440301', '550e8400-e29b-41d4-a716-446655440101', '550e8400-e29b-41d4-a716-446655440052'),
('550e8400-e29b-41d4-a716-446655440302', '550e8400-e29b-41d4-a716-446655440101', '550e8400-e29b-41d4-a716-446655440053'),
('550e8400-e29b-41d4-a716-446655440303', '550e8400-e29b-41d4-a716-446655440101', '550e8400-e29b-41d4-a716-446655440054'),
('550e8400-e29b-41d4-a716-446655440304', '550e8400-e29b-41d4-a716-446655440101', '550e8400-e29b-41d4-a716-446655440055'),
('550e8400-e29b-41d4-a716-446655440305', '550e8400-e29b-41d4-a716-446655440101', '550e8400-e29b-41d4-a716-446655440056'),
('550e8400-e29b-41d4-a716-446655440306', '550e8400-e29b-41d4-a716-446655440101', '550e8400-e29b-41d4-a716-446655440057'),
('550e8400-e29b-41d4-a716-446655440307', '550e8400-e29b-41d4-a716-446655440101', '550e8400-e29b-41d4-a716-446655440058'),
('550e8400-e29b-41d4-a716-446655440308', '550e8400-e29b-41d4-a716-446655440101', '550e8400-e29b-41d4-a716-446655440059') ON CONFLICT DO NOTHING;

INSERT INTO scorecard_holes (id, scorecard_id, hole_id) VALUES
('550e8400-e29b-41d4-a716-446655440400', '550e8400-e29b-41d4-a716-446655440102', '550e8400-e29b-41d4-a716-446655440060'),
('550e8400-e29b-41d4-a716-446655440401', '550e8400-e29b-41d4-a716-446655440102', '550e8400-e29b-41d4-a716-446655440061'),
('550e8400-e29b-41d4-a716-446655440402', '550e8400-e29b-41d4-a716-446655440102', '550e8400-e29b-41d4-a716-446655440062'),
('550e8400-e29b-41d4-a716-446655440403', '550e8400-e29b-41d4-a716-446655440102', '550e8400-e29b-41d4-a716-446655440063'),
('550e8400-e29b-41d4-a716-446655440404', '550e8400-e29b-41d4-a716-446655440102', '550e8400-e29b-41d4-a716-446655440064'),
('550e8400-e29b-41d4-a716-446655440405', '550e8400-e29b-41d4-a716-446655440102', '550e8400-e29b-41d4-a716-446655440065'),
('550e8400-e29b-41d4-a716-446655440406', '550e8400-e29b-41d4-a716-446655440102', '550e8400-e29b-41d4-a716-446655440066'),
('550e8400-e29b-41d4-a716-446655440407', '550e8400-e29b-41d4-a716-446655440102', '550e8400-e29b-41d4-a716-446655440067'),
('550e8400-e29b-41d4-a716-446655440408', '550e8400-e29b-41d4-a716-446655440102', '550e8400-e29b-41d4-a716-446655440068') ON CONFLICT DO NOTHING;

-- Link scorecard holes to tee boxes (Mens & Womens as defaults)
INSERT INTO scorecard_hole_tee_boxes (scorecard_hole_id, tee_box_id)
SELECT sh.id, tb.id
FROM scorecard_holes sh
JOIN tee_boxes tb ON tb.name IN ('Gents', 'Ladies')
WHERE sh.scorecard_id IN (
    '550e8400-e29b-41d4-a716-446655440100',
    '550e8400-e29b-41d4-a716-446655440101',
    '550e8400-e29b-41d4-a716-446655440102'
)
ON CONFLICT DO NOTHING;


INSERT INTO settings (entity_type, entity_id, setting_key, setting_value, category, description, is_public)
SELECT 'game_format',
       gf.id,
       regexp_replace(lower(gf.name), '[^a-z0-9]+', '_', 'g'),
       CASE gf.name
         WHEN 'Stroke Play' THEN '{"scoring":{"net_scoring_enabled":true},"penalties":{"max_score_per_hole":null}}'
         WHEN 'Stableford' THEN '{"scoring":{"net_scoring_enabled":true},"points":{"double_bogey_or_worse":0,"bogey":1,"par":2,"birdie":3,"eagle":4,"albatross":5}}'
         WHEN 'Match Play' THEN '{"match":{"holes_up_target":null}}'
         WHEN 'Fourball (Better Ball)' THEN '{"team":{"count_best_n_scores":1}}'
         WHEN 'Best Ball (Team)' THEN '{"team":{"count_best_n_scores":1}}'
         WHEN 'Foursomes (Alternate Shot)' THEN '{"pairing":{"alternate_shot":true}}'
         WHEN 'Scramble' THEN '{"scramble":{"min_drives_per_player":null}}'
         WHEN 'Chapman (Pinehurst)' THEN '{"pairing":{"pinehurst_rules":true}}'
         WHEN 'Shamble' THEN '{"shamble":{"best_drive_then_own_ball":true}}'
         ELSE '{}'::jsonb
       END::jsonb,
       'general',
       'Default settings for game format',
       true
FROM game_formats gf
ON CONFLICT DO NOTHING;


-- System Settings (Global Configuration)
UPDATE settings
SET
    category = 'general',
    setting_value = jsonb_set('{
        "general": {
            "app_name": "TYB Golf",
            "app_version": "1.0.0",
            "maintenance_mode": false,
            "registration_enabled": true,
            "support_email": "support@tybigrcc.ng",
            "analytics_enabled": true,
            "backup_frequency_hours": 24,
            "google_play_link": "https://play.google.com/store/apps/details?id=com.tyb.igcc&hl=en",
            "website_link": "",
            "app_logo_url": "http://localhost:7104/public/branding/app-logo.png",
            "membership_sync_mode": "auto",
            "deeplinks": {
                "tee_time_payment": "tybgolf://payment-callback?deeplink=%2Fbooking",
                "membership_payment": "tybgolf://payment-callback?deeplink=%2Fmembership",
                "tournament_payment": "tybgolf://payment-callback?deeplink=%2Ftournaments",
                "green_fee_payment": "tybgolf://payment-callback?deeplink=%2Frounds",
                "general_payment": "tybgolf://payment-callback"
            }
        },
        "booking": {
            "booking_window_days": 30,
            "booking_cancellation_hours": 24,
            "max_players_per_tee_time": 4,
            "tee_time_interval_minutes": 15
        },
        "handicap": {
            "max_handicap": 54.0,
            "min_handicap": 0.0,
            "handicap_calculation_rounds": 20,
            "handicap_revision_frequency": "monthly"
        },
        "payment": {
            "payment_currency": "USD",
            "payment_timeout_minutes": 15,
            "refund_policy_days": 7,
            "green_fee_amount": 10000,
            "green_fee_account_overrides": {},
            "tee_time_account_overrides": {},
            "enforce_guest_green_fee_before_activation": true,
            "webhook_fallback_verify_transaction": true
        },
        "notification": {
            "notification_email_enabled": true,
            "notification_sms_enabled": false,
            "notification_push_enabled": true,
            "notification_in_app_enabled": true,
            "notification_idempotency_ttl_seconds": 600,
            "notification_android_provider_order": ["fcm", "expo"],
            "notification_ios_provider_order": ["apns", "expo"],
            "notification_voip_enabled": true,
            "notification_pushkit_enabled": true,
            "notification_callkit_enabled": true,
            "membership_expiry_reminder_days": [30, 7, 1],
            "membership_reminder_interval_hours": 24,
            "payment_notification_emails": ["support@tybigrcc.ng"]
        },
        "uploads": {
            "max_file_upload_size_mb": 10,
            "allowed_file_types": ["jpg", "jpeg", "png", "pdf"]
        },
        "security": {
            "two_factor_auth_required": false,
            "password_min_length": 8,
            "api_rate_limit_per_hour": 1000
        },
        "integrations": {
            "weather_api_enabled": true
        },
        "cronjobs": {
            "backup_enabled": true,
            "backup_interval_hours": 24,
            "cleanup_expired_bookings_enabled": true,
            "cleanup_interval_minutes": 10,
            "tee_time_reminders_enabled": true,
            "tee_time_reminders_interval_minutes": 5,
            "tee_time_reminder_offsets_minutes": [1440, 60, 15],
            "tee_time_reminder_dispatch_window_minutes": 5,
            "tee_time_auto_generation_enabled": true,
            "tee_time_auto_generation_interval_hours": 24
        },
        "tee_time_generation": {
            "member_base_price": 1000.0,
            "non_member_base_price": 10000.0,
            "discount_percentage": 0.0,
            "time_interval_minutes": 10,
            "start_time": "05:30",
            "end_time": "17:30",
            "auto_generate_enabled": true,
            "generate_days_ahead": 7
        }
    }'::jsonb,
    '{general,website_link}',
    to_jsonb(
        COALESCE(
            NULLIF(setting_value->'general'->>'website_link', ''),
            ''::text
        )
    ),
    true
    ),
    description = 'System-wide settings bundle',
    is_public = true,
    updated_at = CURRENT_TIMESTAMP
WHERE entity_type = 'system'
  AND setting_key = 'system_settings'
  AND entity_id IS NULL;

INSERT INTO settings (entity_type, entity_id, category, setting_key, setting_value, description, is_public)
SELECT
    'system',
    NULL,
    'general',
    'system_settings',
    '{
        "general": {
            "app_name": "TYB Golf",
            "app_version": "1.0.0",
            "maintenance_mode": false,
            "registration_enabled": true,
            "support_email": "support@tybigrcc.ng",
            "analytics_enabled": true,
            "backup_frequency_hours": 24,
            "google_play_link": "https://play.google.com/store/apps/details?id=com.tyb.igcc&hl=en",
            "website_link": "",
            "app_logo_url": "http://localhost:7104/public/branding/app-logo.png",
            "membership_sync_mode": "auto",
            "deeplinks": {
                "tee_time_payment": "tybgolf://payment-callback?deeplink=%2Fbooking",
                "membership_payment": "tybgolf://payment-callback?deeplink=%2Fmembership",
                "tournament_payment": "tybgolf://payment-callback?deeplink=%2Ftournaments",
                "green_fee_payment": "tybgolf://payment-callback?deeplink=%2Frounds",
                "general_payment": "tybgolf://payment-callback"
            }
        },
        "booking": {
            "booking_window_days": 30,
            "booking_cancellation_hours": 24,
            "max_players_per_tee_time": 4,
            "tee_time_interval_minutes": 15
        },
        "handicap": {
            "max_handicap": 54.0,
            "min_handicap": 0.0,
            "handicap_calculation_rounds": 20,
            "handicap_revision_frequency": "monthly"
        },
        "payment": {
            "payment_currency": "USD",
            "payment_timeout_minutes": 15,
            "refund_policy_days": 7,
            "green_fee_amount": 10000,
            "green_fee_account_overrides": {},
            "tee_time_account_overrides": {},
            "enforce_guest_green_fee_before_activation": true,
            "webhook_fallback_verify_transaction": true
        },
        "notification": {
            "notification_email_enabled": true,
            "notification_sms_enabled": false,
            "notification_push_enabled": true,
            "notification_in_app_enabled": true,
            "notification_idempotency_ttl_seconds": 600,
            "notification_android_provider_order": ["fcm", "expo"],
            "notification_ios_provider_order": ["apns", "expo"],
            "notification_voip_enabled": true,
            "notification_pushkit_enabled": true,
            "notification_callkit_enabled": true,
            "membership_expiry_reminder_days": [30, 7, 1],
            "membership_reminder_interval_hours": 24,
            "payment_notification_emails": ["support@tybigrcc.ng"]
        },
        "uploads": {
            "max_file_upload_size_mb": 10,
            "allowed_file_types": ["jpg", "jpeg", "png", "pdf"]
        },
        "security": {
            "two_factor_auth_required": false,
            "password_min_length": 8,
            "api_rate_limit_per_hour": 1000
        },
        "integrations": {
            "weather_api_enabled": true
        },
        "cronjobs": {
            "backup_enabled": true,
            "backup_interval_hours": 24,
            "cleanup_expired_bookings_enabled": true,
            "cleanup_interval_minutes": 10,
            "tee_time_reminders_enabled": true,
            "tee_time_reminders_interval_minutes": 5,
            "tee_time_reminder_offsets_minutes": [1440, 60, 15],
            "tee_time_reminder_dispatch_window_minutes": 5,
            "tee_time_auto_generation_enabled": true,
            "tee_time_auto_generation_interval_hours": 24
        },
        "tee_time_generation": {
            "member_base_price": 1000.0,
            "non_member_base_price": 10000.0,
            "discount_percentage": 0.0,
            "time_interval_minutes": 10,
            "start_time": "05:30",
            "end_time": "17:30",
            "auto_generate_enabled": true,
            "generate_days_ahead": 7
        }
    }'::jsonb,
    'System-wide settings bundle',
    true
WHERE NOT EXISTS (
    SELECT 1
    FROM settings
    WHERE entity_type = 'system'
      AND setting_key = 'system_settings'
      AND entity_id IS NULL
);

-- ==============================================
-- ENVIRONMENT-SPECIFIC SEEDS
-- ==============================================

DO $$
BEGIN
  IF current_setting('app.env', true) IN ('prod') THEN
    INSERT INTO accounts (id, first_name, last_name, gender, date_of_birth, email, username, password_hash, tybid, account_type, is_active, is_verified) VALUES
    ('550e8400-e29b-41d4-a716-446655440042', 'Admin', 'User', 'male', '1980-01-01', 'admin@tybgolf.com', 'admin', '$argon2id$v=19$m=65536,t=3,p=4$oPRei/F+b40xJmRM6b1Xig$p8LyLoT0nzbT+D45V7sre/Q+WhU2u33wuwjaWB+W/DM', 'AD/001', 'admin', true, true) ON CONFLICT DO NOTHING;

    INSERT INTO accounts (id, first_name, last_name, gender, date_of_birth, email, username, password_hash, tybid, account_type, is_active, is_verified) VALUES
    ('550e8400-e29b-41d4-a716-446655440500', 'Production', 'Golfer', 'male', '1990-01-01', 'golfer@tybgolf.com', 'golfer', '$argon2id$v=19$m=65536,t=3,p=4$oPRei/F+b40xJmRM6b1Xig$p8LyLoT0nzbT+D45V7sre/Q+WhU2u33wuwjaWB+W/DM', 'PR/002', 'golfer', true, true) ON CONFLICT DO NOTHING;
    
    INSERT INTO golfers (id, account_id, handicap, club_id) VALUES
    ('550e8400-e29b-41d4-a716-446655440501', '550e8400-e29b-41d4-a716-446655440500', 10.0, '550e8400-e29b-41d4-a716-446655440000') ON CONFLICT DO NOTHING; 
 

  END IF;
END $$;


DO $$
BEGIN
  IF current_setting('app.env', true) IN ('local', 'dev', 'staging') THEN

-- Payment Accounts
  INSERT INTO payment_accounts (id, account_name, description, account_number, bank_name, bank_code, account_holder_name, is_active, created_by) VALUES
  ('550e8400-e29b-41d4-a716-446655440256', 'Account 1', 'Primary account for tee time booking payments', '4566614594', 'Fidelity Bank', '070', 'Oluwatosin Bamgboye', true, NULL),
  ('550e8400-e29b-41d4-a716-446655440257', 'Account 2', 'Primary account for membership subscription payments', '0218071219', 'GTBank', '058', 'Oluwatosin Bamgboye', true, NULL) ON CONFLICT DO NOTHING;

-- Clubs (Lookup Table)
INSERT INTO clubs (id, name, description, location, website_url, contact_email, contact_phone) VALUES
('550e8400-e29b-41d4-a716-446655440000', 'Ikoyi Club 1938', 'Premier private members club with championship golf course in Lagos', 'Ikoyi, Lagos', 'https://www.ikoyiclub1938.com', 'info@ikoyiclub1938.com', '+234-1-269-1234'),
('550e8400-e29b-41d4-a716-446655440001', 'Lagos Country Club', 'Historic golf club established in 1925 with 18-hole championship course', 'Ikeja, Lagos', 'https://www.lagoscountryclub.com', 'info@lagoscountryclub.com', '+234-1-234-5678'),
('550e8400-e29b-41d4-a716-446655440002', 'Abuja Golf Club', 'Modern championship golf course in the capital city', 'Abuja, FCT', 'https://www.abujagolfclub.com', 'info@abujagolfclub.com', '+234-9-234-5678'),
('550e8400-e29b-41d4-a716-446655440003', 'Port Harcourt Golf Club', 'Championship course in the oil-rich Niger Delta region', 'Port Harcourt, Rivers', 'https://www.phgolfclub.com', 'info@phgolfclub.com', '+234-84-123-4567'),
('550e8400-e29b-41d4-a716-446655440004', 'Kano Golf Club', 'Northern Nigeria premier golf destination with challenging course', 'Kano, Kano State', 'https://www.kanogolfclub.com', 'info@kanogolfclub.com', '+234-64-123-4567'),
('550e8400-e29b-41d4-a716-446655440005', 'Ibadan Golf Club', 'Historic golf club in the ancient city of Ibadan', 'Ibadan, Oyo State', 'https://www.ibadangolfclub.com', 'info@ibadangolfclub.com', '+234-2-123-4567'),
('550e8400-e29b-41d4-a716-446655440006', 'Calabar Golf Club', 'Coastal golf course with scenic views in Cross River State', 'Calabar, Cross River', 'https://www.calabargolfclub.com', 'info@calabargolfclub.com', '+234-87-123-4567'),
('550e8400-e29b-41d4-a716-446655440007', 'Kaduna Golf Club', 'Northern Nigeria championship course with mountain views', 'Kaduna, Kaduna State', 'https://www.kadunagolfclub.com', 'info@kadunagolfclub.com', '+234-62-123-4567'),
('550e8400-e29b-41d4-a716-446655440008', 'Enugu Golf Club', 'Eastern Nigeria premier golf destination', 'Enugu, Enugu State', 'https://www.enugugolfclub.com', 'info@enugugolfclub.com', '+234-42-123-4567'),
('550e8400-e29b-41d4-a716-446655440009', 'Jos Golf Club', 'Highland golf course with cool climate and scenic views', 'Jos, Plateau State', 'https://www.josgolfclub.com', 'info@josgolfclub.com', '+234-73-123-4567') ON CONFLICT DO NOTHING;

-- Accounts
INSERT INTO accounts (id, first_name, last_name, gender, date_of_birth, email, username, password_hash, tybid, account_type, is_active, is_verified) VALUES
-- Ordered by membership start_date (2024-01-01) or created_at
('550e8400-e29b-41d4-a716-446655440033', 'John', 'Smith', 'male', '1985-06-15', 'john.smith@email.com', 'johnsmith', '$argon2id$v=19$m=65536,t=3,p=4$oPRei/F+b40xJmRM6b1Xig$p8LyLoT0nzbT+D45V7sre/Q+WhU2u33wuwjaWB+W/DM', 'JO/001', 'golfer', true, true), -- membership start: 2024-01-01
('550e8400-e29b-41d4-a716-446655440036', 'Emma', 'Davis', 'female', '1992-07-14', 'emma.davis@email.com', 'emmad', '$argon2id$v=19$m=65536,t=3,p=4$oPRei/F+b40xJmRM6b1Xig$p8LyLoT0nzbT+D45V7sre/Q+WhU2u33wuwjaWB+W/DM', 'EM/002', 'golfer', true, true), -- membership start: 2024-01-01
('550e8400-e29b-41d4-a716-446655440037', 'David', 'Brown', 'male', '1983-09-30', 'david.brown@email.com', 'davidb', '$argon2id$v=19$m=65536,t=3,p=4$oPRei/F+b40xJmRM6b1Xig$p8LyLoT0nzbT+D45V7sre/Q+WhU2u33wuwjaWB+W/DM', 'DA/003', 'golfer', true, true), -- membership start: 2024-01-01
('550e8400-e29b-41d4-a716-446655440034', 'Sarah', 'Johnson', 'female', '1990-03-22', 'sarah.johnson@email.com', 'sarahj', '$argon2id$v=19$m=65536,t=3,p=4$oPRei/F+b40xJmRM6b1Xig$p8LyLoT0nzbT+D45V7sre/Q+WhU2u33wuwjaWB+W/DM', 'SA/004', 'golfer', true, true), -- membership start: 2024-01-15
-- Accounts without memberships, ordered by created_at
('550e8400-e29b-41d4-a716-446655440035', 'Mike', 'Wilson', 'male', '1978-11-08', 'mike.wilson@email.com', 'mikew', '$argon2id$v=19$m=65536,t=3,p=4$oPRei/F+b40xJmRM6b1Xig$p8LyLoT0nzbT+D45V7sre/Q+WhU2u33wuwjaWB+W/DM', 'MI/005', 'golfer', true, true),
('550e8400-e29b-41d4-a716-446655440038', 'Lisa', 'Garcia', 'female', '1987-12-05', 'lisa.garcia@email.com', 'lisag', '$argon2id$v=19$m=65536,t=3,p=4$oPRei/F+b40xJmRM6b1Xig$p8LyLoT0nzbT+D45V7sre/Q+WhU2u33wuwjaWB+W/DM', 'LI/006', 'golfer', true, true),
('550e8400-e29b-41d4-a716-446655440039', 'Robert', 'Miller', 'male', '1975-04-18', 'robert.miller@email.com', 'robertm', '$argon2id$v=19$m=65536,t=3,p=4$oPRei/F+b40xJmRM6b1Xig$p8LyLoT0nzbT+D45V7sre/Q+WhU2u33wuwjaWB+W/DM', 'RO/007', 'golfer', true, true),
('550e8400-e29b-41d4-a716-446655440040', 'Jennifer', 'Taylor', 'female', '1989-01-25', 'jennifer.taylor@email.com', 'jennifert', '$argon2id$v=19$m=65536,t=3,p=4$oPRei/F+b40xJmRM6b1Xig$p8LyLoT0nzbT+D45V7sre/Q+WhU2u33wuwjaWB+W/DM', 'JE/008', 'golfer', true, true),
('550e8400-e29b-41d4-a716-446655440041', 'James', 'Anderson', 'male', '1981-08-12', 'james.anderson@email.com', 'jamesa', '$argon2id$v=19$m=65536,t=3,p=4$oPRei/F+b40xJmRM6b1Xig$p8LyLoT0nzbT+D45V7sre/Q+WhU2u33wuwjaWB+W/DM', 'JA/009', 'staff', true, true),
    ('550e8400-e29b-41d4-a716-446655440042', 'Admin', 'User', 'male', '1980-01-01', 'admin@tybgolf.com', 'admin', '$argon2id$v=19$m=65536,t=3,p=4$oPRei/F+b40xJmRM6b1Xig$p8LyLoT0nzbT+D45V7sre/Q+WhU2u33wuwjaWB+W/DM', 'AD/010', 'admin', true, true),
('550e8400-e29b-41d4-a716-446655440043', 'Maria', 'Rodriguez', 'female', '1984-05-20', 'maria.rodriguez@email.com', 'mariar', '$argon2id$v=19$m=65536,t=3,p=4$oPRei/F+b40xJmRM6b1Xig$p8LyLoT0nzbT+D45V7sre/Q+WhU2u33wuwjaWB+W/DM', 'MA/011', 'staff', true, true),
('550e8400-e29b-41d4-a716-446655440044', 'Michael', 'Thompson', 'male', '1979-11-03', 'michael.thompson@email.com', 'michaelt', '$argon2id$v=19$m=65536,t=3,p=4$oPRei/F+b40xJmRM6b1Xig$p8LyLoT0nzbT+D45V7sre/Q+WhU2u33wuwjaWB+W/DM', 'MI/012', 'staff', true, true),
('550e8400-e29b-41d4-a716-446655440045', 'Alex', 'Chen', 'male', '1991-02-14', 'alex.chen@email.com', 'alexc', '$argon2id$v=19$m=65536,t=3,p=4$oPRei/F+b40xJmRM6b1Xig$p8LyLoT0nzbT+D45V7sre/Q+WhU2u33wuwjaWB+W/DM', 'AL/013', 'dev', true, true),
('550e8400-e29b-41d4-a716-446655440046', 'Sarah', 'Kim', 'female', '1988-09-28', 'sarah.kim@email.com', 'sarahk', '$argon2id$v=19$m=65536,t=3,p=4$oPRei/F+b40xJmRM6b1Xig$p8LyLoT0nzbT+D45V7sre/Q+WhU2u33wuwjaWB+W/DM', 'SA/014', 'dev', true, true),
-- Test password for both: Password123!
('550e8400-e29b-41d4-a716-446655440600', 'Sam', 'Starter', 'male', '1990-05-10', 'starter@tybgolf.com', 'samstarter', '$argon2id$v=19$m=65536,t=3,p=4$9r43hnDuXWuN8f6fcy7F2A$jLn3DEyVBNc/BtEelui0/EHXBjTISTUcY14qFuzLtiQ', 'ST/001', 'starter', true, true),
('550e8400-e29b-41d4-a716-446655440601', 'Mia', 'Marshal', 'female', '1990-05-10', 'marshal@tybgolf.com', 'miamarshal', '$argon2id$v=19$m=65536,t=3,p=4$9r43hnDuXWuN8f6fcy7F2A$jLn3DEyVBNc/BtEelui0/EHXBjTISTUcY14qFuzLtiQ', 'MA/001', 'marshal', true, true) ON CONFLICT DO NOTHING;

-- Golfers
INSERT INTO golfers (id, account_id, handicap, club_id) VALUES
('550e8400-e29b-41d4-a716-446655440047', '550e8400-e29b-41d4-a716-446655440033', 12.5, '550e8400-e29b-41d4-a716-446655440000'), -- John Smith -> Ikoyi Club 1938
('550e8400-e29b-41d4-a716-446655440048', '550e8400-e29b-41d4-a716-446655440034', 8.2, '550e8400-e29b-41d4-a716-446655440001'), -- Sarah Johnson -> Lagos Country Club
('550e8400-e29b-41d4-a716-446655440049', '550e8400-e29b-41d4-a716-446655440035', 18.7, '550e8400-e29b-41d4-a716-446655440002'), -- Mike Wilson -> Abuja Golf Club
('550e8400-e29b-41d4-a716-446655440050', '550e8400-e29b-41d4-a716-446655440036', 5.1, '550e8400-e29b-41d4-a716-446655440003'), -- Emma Davis -> Port Harcourt Golf Club
('550e8400-e29b-41d4-a716-446655440051', '550e8400-e29b-41d4-a716-446655440037', 22.3, '550e8400-e29b-41d4-a716-446655440004'), -- David Brown -> Kano Golf Club
('550e8400-e29b-41d4-a716-446655440052', '550e8400-e29b-41d4-a716-446655440038', 15.8, '550e8400-e29b-41d4-a716-446655440005'), -- Lisa Garcia -> Ibadan Golf Club
('550e8400-e29b-41d4-a716-446655440053', '550e8400-e29b-41d4-a716-446655440039', 2.4, '550e8400-e29b-41d4-a716-446655440006'), -- Robert Miller -> Calabar Golf Club
('550e8400-e29b-41d4-a716-446655440054', '550e8400-e29b-41d4-a716-446655440040', 9.6, '550e8400-e29b-41d4-a716-446655440007') ON CONFLICT DO NOTHING; -- Jennifer Taylor -> Kaduna Golf Club

-- Rounds
INSERT INTO rounds (id, name, type, game_format_id, scorecard_id, code, hole_type, hole_count, starting_hole, start_date, notes, is_complete, created_by) VALUES
('550e8400-e29b-41d4-a716-446655440118', 'Saturday Morning Round', 'regular', (SELECT id FROM game_formats WHERE name='Stroke Play'), '550e8400-e29b-41d4-a716-446655440100', 'RND001', 'full_18', 18, 1, '2024-01-15', 'Great weather, course in excellent condition', true, '550e8400-e29b-41d4-a716-446655440033'),
('550e8400-e29b-41d4-a716-446655440119', 'Windy Challenge', 'regular', (SELECT id FROM game_formats WHERE name='Stroke Play'), '550e8400-e29b-41d4-a716-446655440100', 'RND002', 'full_18', 18, 1, '2024-01-20', 'Windy conditions, challenging round', true, '550e8400-e29b-41d4-a716-446655440034'),
('550e8400-e29b-41d4-a716-446655440120', 'Practice for Tournament', 'practice', (SELECT id FROM game_formats WHERE name='Stroke Play'), '550e8400-e29b-41d4-a716-446655440101', 'RND003', 'front_9', 9, 1, '2024-01-22', 'Practice round for upcoming tournament', false, '550e8400-e29b-41d4-a716-446655440035'),
('550e8400-e29b-41d4-a716-446655440121', 'Weekend with Friends', 'casual', (SELECT id FROM game_formats WHERE name='Stroke Play'), '550e8400-e29b-41d4-a716-446655440100', 'RND004', 'full_18', 18, 1, '2024-01-25', 'Weekend round with friends', true, '550e8400-e29b-41d4-a716-446655440036'),
('550e8400-e29b-41d4-a716-446655440122', 'First Time at Course', 'regular', (SELECT id FROM game_formats WHERE name='Stroke Play'), '550e8400-e29b-41d4-a716-446655440102', 'RND005', 'back_9', 9, 10, '2024-01-28', 'First time playing this course', true, '550e8400-e29b-41d4-a716-446655440037') ON CONFLICT DO NOTHING;

-- Round Participants
INSERT INTO round_participants (id, round_id, account_id, status) VALUES
-- Round 1: John Smith and Sarah Johnson playing together
('550e8400-e29b-41d4-a716-446655440300', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440033', 'completed'),
('550e8400-e29b-41d4-a716-446655440301', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440034', 'completed'),
-- Round 2: Sarah Johnson playing solo
('550e8400-e29b-41d4-a716-446655440302', '550e8400-e29b-41d4-a716-446655440119', '550e8400-e29b-41d4-a716-446655440034', 'completed'),
-- Round 3: Mike Wilson invited (not yet joined)
('550e8400-e29b-41d4-a716-446655440303', '550e8400-e29b-41d4-a716-446655440120', '550e8400-e29b-41d4-a716-446655440035', 'invited'),
-- Round 4: Emma Davis with friends
('550e8400-e29b-41d4-a716-446655440304', '550e8400-e29b-41d4-a716-446655440121', '550e8400-e29b-41d4-a716-446655440036', 'completed'),
('550e8400-e29b-41d4-a716-446655440305', '550e8400-e29b-41d4-a716-446655440121', '550e8400-e29b-41d4-a716-446655440037', 'completed'),
-- Round 5: David Brown playing solo
('550e8400-e29b-41d4-a716-446655440306', '550e8400-e29b-41d4-a716-446655440122', '550e8400-e29b-41d4-a716-446655440037', 'completed') ON CONFLICT DO NOTHING;

-- Round Scores (Sample scores for John Smith - Round 1)
-- Using round creator as entered_by (round created_by: '550e8400-e29b-41d4-a716-446655440033')
INSERT INTO round_scores (id, round_id, account_id, entered_by, hole_number, strokes, notes) VALUES
-- John Smith - Round 1 (entered by round creator)
('550e8400-e29b-41d4-a716-446655440123', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440033', 1, 5, 'Missed green, good up and down'),
('550e8400-e29b-41d4-a716-446655440124', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440033', 2, 4, 'Tee shot in water'),
('550e8400-e29b-41d4-a716-446655440125', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440033', 3, 6, 'Penalty stroke for lost ball'),
('550e8400-e29b-41d4-a716-446655440126', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440033', 4, 4, 'Great approach shot'),
('550e8400-e29b-41d4-a716-446655440127', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440033', 5, 5, 'Tough pin position'),
('550e8400-e29b-41d4-a716-446655440128', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440033', 6, 3, 'Great tee shot'),
('550e8400-e29b-41d4-a716-446655440129', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440033', 7, 4, 'Solid par'),
('550e8400-e29b-41d4-a716-446655440130', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440033', 8, 5, 'Missed birdie putt'),
('550e8400-e29b-41d4-a716-446655440131', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440033', 9, 4, 'Good finish to front nine'),
('550e8400-e29b-41d4-a716-446655440132', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440033', 10, 4, 'Solid start to back nine'),
('550e8400-e29b-41d4-a716-446655440133', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440033', 11, 4, 'Good recovery'),
('550e8400-e29b-41d4-a716-446655440134', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440033', 12, 6, 'Tough hole'),
('550e8400-e29b-41d4-a716-446655440135', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440033', 13, 4, 'Great approach'),
('550e8400-e29b-41d4-a716-446655440136', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440033', 14, 3, 'Nice birdie'),
('550e8400-e29b-41d4-a716-446655440137', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440033', 15, 4, 'Solid par'),
('550e8400-e29b-41d4-a716-446655440138', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440033', 16, 5, 'Missed eagle putt'),
('550e8400-e29b-41d4-a716-446655440139', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440033', 17, 3, 'Great tee shot'),
('550e8400-e29b-41d4-a716-446655440140', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440033', 18, 4, 'Good finish') ON CONFLICT DO NOTHING;

-- Round Scores (Sample scores for Sarah Johnson - Round 1)
-- Using round creator as entered_by (round created_by: '550e8400-e29b-41d4-a716-446655440033')
-- Note: In real scenario, John (creator) enters scores for Sarah (participant)
INSERT INTO round_scores (id, round_id, account_id, entered_by, hole_number, strokes, notes) VALUES
-- Sarah Johnson - Round 1 (entered by round creator)
('550e8400-e29b-41d4-a716-446655440141', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440033', 1, 4, 'Great start'),
('550e8400-e29b-41d4-a716-446655440142', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440033', 2, 3, 'Nice birdie'),
('550e8400-e29b-41d4-a716-446655440143', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440033', 3, 5, 'Good par'),
('550e8400-e29b-41d4-a716-446655440144', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440033', 4, 4, 'Solid par'),
('550e8400-e29b-41d4-a716-446655440145', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440033', 5, 4, 'Great birdie'),
('550e8400-e29b-41d4-a716-446655440146', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440033', 6, 3, 'Perfect tee shot'),
('550e8400-e29b-41d4-a716-446655440147', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440033', 7, 4, 'Good par'),
('550e8400-e29b-41d4-a716-446655440148', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440033', 8, 5, 'Solid par'),
('550e8400-e29b-41d4-a716-446655440149', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440033', 9, 4, 'Good finish'),
('550e8400-e29b-41d4-a716-446655440150', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440033', 10, 4, 'Solid start to back nine'),
('550e8400-e29b-41d4-a716-446655440151', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440033', 11, 3, 'Great birdie'),
('550e8400-e29b-41d4-a716-446655440152', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440033', 12, 5, 'Good par'),
('550e8400-e29b-41d4-a716-446655440153', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440033', 13, 4, 'Solid par'),
('550e8400-e29b-41d4-a716-446655440154', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440033', 14, 3, 'Another birdie'),
('550e8400-e29b-41d4-a716-446655440155', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440033', 15, 4, 'Good par'),
('550e8400-e29b-41d4-a716-446655440156', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440033', 16, 5, 'Solid par'),
('550e8400-e29b-41d4-a716-446655440157', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440033', 17, 3, 'Great birdie'),
('550e8400-e29b-41d4-a716-446655440158', '550e8400-e29b-41d4-a716-446655440118', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440033', 18, 4, 'Excellent finish') ON CONFLICT DO NOTHING;

-- Tournaments
INSERT INTO tournaments (
  id, name, description, tournament_code, tournament_type, format, status,
  registration_start_date, registration_end_date, start_date, end_date,
  max_participants, min_participants, entry_fee, handicap_required,
  min_handicap, max_handicap, prizes, rules, terms_and_conditions,
  number_of_rounds, created_by, is_active, is_public
) VALUES
('550e8400-e29b-41d4-a716-446655440300', 'Spring Team Open', 'Season opener team tournament', 'TOURN_0001', 'stroke_play', 'team', 'open_registration',
 '2025-03-01', '2025-03-20', '2025-03-22', '2025-03-23',
 32, 2, 0.00, false,
 NULL, NULL, NULL,
 'Follow R&A rules', 'All players must adhere to club policies',
 2, '550e8400-e29b-41d4-a716-446655440042', true, true),
('550e8400-e29b-41d4-a716-446655440301', 'Corporate Classic', 'Company team classic', 'TOURN_0002', 'stroke_play', 'team', 'draft',
 '2025-04-01', '2025-04-25', '2025-04-27', '2025-04-27',
 24, 2, 25.00, false,
 NULL, NULL, NULL,
 'Local rules apply', 'Entry fee non-refundable after close',
 1, '550e8400-e29b-41d4-a716-446655440042', true, true)
ON CONFLICT DO NOTHING;

-- Tournament Teams (for team tournaments)
INSERT INTO tournament_teams (id, tournament_id, team_name, status) VALUES
('550e8400-e29b-41d4-a716-446655440310', '550e8400-e29b-41d4-a716-446655440300', 'Team Eagles', 'active'),
('550e8400-e29b-41d4-a716-446655440311', '550e8400-e29b-41d4-a716-446655440300', 'Team Hawks', 'active'),
('550e8400-e29b-41d4-a716-446655440312', '550e8400-e29b-41d4-a716-446655440301', 'Team Alpha', 'active')
ON CONFLICT DO NOTHING;

-- Team Members
INSERT INTO tournament_team_members (id, team_id, account_id, role, joined_at) VALUES
('550e8400-e29b-41d4-a716-446655440320', '550e8400-e29b-41d4-a716-446655440310', '550e8400-e29b-41d4-a716-446655440033', 'captain', CURRENT_TIMESTAMP), -- John
('550e8400-e29b-41d4-a716-446655440321', '550e8400-e29b-41d4-a716-446655440310', '550e8400-e29b-41d4-a716-446655440034', 'member', CURRENT_TIMESTAMP), -- Sarah
('550e8400-e29b-41d4-a716-446655440322', '550e8400-e29b-41d4-a716-446655440311', '550e8400-e29b-41d4-a716-446655440035', 'captain', CURRENT_TIMESTAMP), -- Mike
('550e8400-e29b-41d4-a716-446655440323', '550e8400-e29b-41d4-a716-446655440311', '550e8400-e29b-41d4-a716-446655440036', 'member', CURRENT_TIMESTAMP), -- Emma
('550e8400-e29b-41d4-a716-446655440324', '550e8400-e29b-41d4-a716-446655440312', '550e8400-e29b-41d4-a716-446655440037', 'captain', CURRENT_TIMESTAMP), -- David
('550e8400-e29b-41d4-a716-446655440325', '550e8400-e29b-41d4-a716-446655440312', '550e8400-e29b-41d4-a716-446655440038', 'member', CURRENT_TIMESTAMP) -- Lisa
ON CONFLICT DO NOTHING;

-- Tournament Registrations (auto-confirm when entry_fee=0)
INSERT INTO tournament_registrations (
  id, tournament_id, account_id, registration_number, status, handicap_at_registration,
  payment_id, payment_status, registration_metadata, registered_at, confirmed_at
) VALUES
('550e8400-e29b-41d4-a716-446655440330', '550e8400-e29b-41d4-a716-446655440300', '550e8400-e29b-41d4-a716-446655440033', 'REG_00001', 'confirmed', 12.5, NULL, 'not_required', '{"note":"leader"}', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
('550e8400-e29b-41d4-a716-446655440331', '550e8400-e29b-41d4-a716-446655440300', '550e8400-e29b-41d4-a716-446655440034', 'REG_00002', 'confirmed', 8.2, NULL, 'not_required', NULL, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
('550e8400-e29b-41d4-a716-446655440332', '550e8400-e29b-41d4-a716-446655440300', '550e8400-e29b-41d4-a716-446655440035', 'REG_00003', 'confirmed', 18.7, NULL, 'not_required', NULL, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
('550e8400-e29b-41d4-a716-446655440333', '550e8400-e29b-41d4-a716-446655440300', '550e8400-e29b-41d4-a716-446655440036', 'REG_00004', 'confirmed', 5.1, NULL, 'not_required', NULL, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
ON CONFLICT DO NOTHING;

-- Tournament Rounds (link existing rounds to tournaments)
INSERT INTO tournament_rounds (id, tournament_id, round_id, round_number, round_date, is_final_round) VALUES
('550e8400-e29b-41d4-a716-446655440340', '550e8400-e29b-41d4-a716-446655440300', '550e8400-e29b-41d4-a716-446655440118', 1, '2024-01-15', false),
('550e8400-e29b-41d4-a716-446655440341', '550e8400-e29b-41d4-a716-446655440300', '550e8400-e29b-41d4-a716-446655440119', 2, '2024-01-20', true),
('550e8400-e29b-41d4-a716-446655440342', '550e8400-e29b-41d4-a716-446655440301', '550e8400-e29b-41d4-a716-446655440121', 1, '2024-01-25', true)
ON CONFLICT DO NOTHING;

-- Tournament Results (team-based and individual-based)
INSERT INTO tournament_results (
  id, tournament_id, team_id, total_score, total_score_relative_to_par, rounds_played, position, status
) VALUES
-- Tournament 300 (Spring Team Open) - 2 rounds
('550e8400-e29b-41d4-a716-446655440360', '550e8400-e29b-41d4-a716-446655440300', '550e8400-e29b-41d4-a716-446655440310', 285, -3, 2, 1, 'completed'), -- Team Eagles (1st place)
('550e8400-e29b-41d4-a716-446655440361', '550e8400-e29b-41d4-a716-446655440300', '550e8400-e29b-41d4-a716-446655440311', 292, 4, 2, 2, 'completed'), -- Team Hawks (2nd place)
-- Tournament 301 (Corporate Classic) - 1 round
('550e8400-e29b-41d4-a716-446655440362', '550e8400-e29b-41d4-a716-446655440301', '550e8400-e29b-41d4-a716-446655440312', 148, -2, 1, 1, 'completed') -- Team Alpha (1st place)
ON CONFLICT DO NOTHING;

-- High-volume dev tournament seed (150 guest players)
-- Useful for scoreboard/pagination/load testing in non-prod environments.
INSERT INTO tournaments (
  id, name, description, tournament_code, tournament_type, format, status,
  registration_start_date, registration_end_date, start_date, end_date,
  max_participants, min_participants, entry_fee, handicap_required,
  number_of_rounds, created_by, is_active, is_public
) VALUES
(
  '660e8400-e29b-41d4-a716-446655440900',
  'Dev Seed Open 150',
  'Development seed tournament with 150 guest participants',
  'TOURN_DEV_0150',
  'stroke_play',
  'individual',
  'open_registration',
  CURRENT_DATE - INTERVAL '2 day',
  CURRENT_DATE + INTERVAL '14 day',
  CURRENT_DATE + INTERVAL '21 day',
  CURRENT_DATE + INTERVAL '25 day',
  200,
  2,
  0.00,
  false,
  5,
  '550e8400-e29b-41d4-a716-446655440042',
  true,
  true
)
ON CONFLICT (id) DO UPDATE
SET
  name = EXCLUDED.name,
  description = EXCLUDED.description,
  tournament_code = EXCLUDED.tournament_code,
  tournament_type = EXCLUDED.tournament_type,
  format = EXCLUDED.format,
  status = EXCLUDED.status,
  registration_start_date = EXCLUDED.registration_start_date,
  registration_end_date = EXCLUDED.registration_end_date,
  start_date = EXCLUDED.start_date,
  end_date = EXCLUDED.end_date,
  max_participants = EXCLUDED.max_participants,
  min_participants = EXCLUDED.min_participants,
  entry_fee = EXCLUDED.entry_fee,
  handicap_required = EXCLUDED.handicap_required,
  number_of_rounds = EXCLUDED.number_of_rounds,
  created_by = EXCLUDED.created_by,
  is_active = EXCLUDED.is_active,
  is_public = EXCLUDED.is_public;

WITH gs AS (
  SELECT generate_series(1, 150) AS n
),
guest_accounts AS (
  SELECT
    (
      substr(md5('dev_guest_account_' || n::text), 1, 8) || '-' ||
      substr(md5('dev_guest_account_' || n::text), 9, 4) || '-' ||
      substr(md5('dev_guest_account_' || n::text), 13, 4) || '-' ||
      substr(md5('dev_guest_account_' || n::text), 17, 4) || '-' ||
      substr(md5('dev_guest_account_' || n::text), 21, 12)
    )::uuid AS account_id,
    n
  FROM gs
)
INSERT INTO accounts (
  id, first_name, last_name, gender, date_of_birth,
  email, username, password_hash, tybid, account_type,
  is_active, is_verified, is_guest
)
SELECT
  ga.account_id,
  'Guest',
  'Player ' || LPAD(ga.n::text, 3, '0'),
  CASE WHEN ga.n % 2 = 0 THEN 'male' ELSE 'female' END,
  DATE '1990-01-01' + ((ga.n % 365) * INTERVAL '1 day'),
  'dev.guest.' || LPAD(ga.n::text, 3, '0') || '@tybgolf.local',
  'devguest' || LPAD(ga.n::text, 3, '0'),
  NULL,
  'DG/' || LPAD(ga.n::text, 3, '0'),
  'golfer',
  true,
  true,
  true
FROM guest_accounts ga
ON CONFLICT (id) DO UPDATE
SET
  first_name = EXCLUDED.first_name,
  last_name = EXCLUDED.last_name,
  gender = EXCLUDED.gender,
  date_of_birth = EXCLUDED.date_of_birth,
  email = EXCLUDED.email,
  username = EXCLUDED.username,
  tybid = EXCLUDED.tybid,
  account_type = EXCLUDED.account_type,
  is_active = EXCLUDED.is_active,
  is_verified = EXCLUDED.is_verified,
  is_guest = EXCLUDED.is_guest;

-- Ensure existing dev-seed guest accounts are normalized to golfer account_type
-- even when created in earlier seed versions.
WITH gs AS (
  SELECT generate_series(1, 150) AS n
),
guest_accounts AS (
  SELECT
    (
      substr(md5('dev_guest_account_' || n::text), 1, 8) || '-' ||
      substr(md5('dev_guest_account_' || n::text), 9, 4) || '-' ||
      substr(md5('dev_guest_account_' || n::text), 13, 4) || '-' ||
      substr(md5('dev_guest_account_' || n::text), 17, 4) || '-' ||
      substr(md5('dev_guest_account_' || n::text), 21, 12)
    )::uuid AS account_id
  FROM gs
)
UPDATE accounts a
SET account_type = 'golfer'
FROM guest_accounts ga
WHERE a.id = ga.account_id
  AND a.is_guest = true;

WITH gs AS (
  SELECT generate_series(1, 150) AS n
),
guest_accounts AS (
  SELECT
    (
      substr(md5('dev_guest_account_' || n::text), 1, 8) || '-' ||
      substr(md5('dev_guest_account_' || n::text), 9, 4) || '-' ||
      substr(md5('dev_guest_account_' || n::text), 13, 4) || '-' ||
      substr(md5('dev_guest_account_' || n::text), 17, 4) || '-' ||
      substr(md5('dev_guest_account_' || n::text), 21, 12)
    )::uuid AS account_id,
    (
      substr(md5('dev_guest_registration_' || n::text), 1, 8) || '-' ||
      substr(md5('dev_guest_registration_' || n::text), 9, 4) || '-' ||
      substr(md5('dev_guest_registration_' || n::text), 13, 4) || '-' ||
      substr(md5('dev_guest_registration_' || n::text), 17, 4) || '-' ||
      substr(md5('dev_guest_registration_' || n::text), 21, 12)
    )::uuid AS registration_id,
    n
  FROM gs
)
INSERT INTO tournament_registrations (
  id, tournament_id, account_id, registration_number, status, registration_role,
  source, registered_by_admin, handicap_at_registration, payment_status,
  registration_metadata, registered_at, confirmed_at
)
SELECT
  ga.registration_id,
  '660e8400-e29b-41d4-a716-446655440900',
  ga.account_id,
  'DEV150-' || LPAD(ga.n::text, 4, '0'),
  'confirmed',
  'player',
  'admin',
  true,
  NULL,
  'not_required',
  jsonb_build_object('seed', true, 'seed_group', 'dev_150_guest_tournament'),
  CURRENT_TIMESTAMP,
  CURRENT_TIMESTAMP
FROM guest_accounts ga
ON CONFLICT (tournament_id, account_id) DO NOTHING;

-- Seed rounds for Dev Seed Open 150 (R1..R5)
INSERT INTO rounds (
  id, name, type, game_format_id, scorecard_id, hole_type, hole_count,
  starting_hole, start_date, start_time, is_complete, created_by
) VALUES
(
  '660e8400-e29b-41d4-a716-446655440901',
  'Dev Seed Open 150 - Round 1',
  'tournament',
  (SELECT id FROM game_formats WHERE name='Stroke Play'),
  '550e8400-e29b-41d4-a716-446655440100',
  'full_18',
  18,
  1,
  CURRENT_DATE + INTERVAL '21 day',
  '08:00:00',
  false,
  '550e8400-e29b-41d4-a716-446655440042'
),
(
  '660e8400-e29b-41d4-a716-446655440902',
  'Dev Seed Open 150 - Round 2',
  'tournament',
  (SELECT id FROM game_formats WHERE name='Stroke Play'),
  '550e8400-e29b-41d4-a716-446655440100',
  'full_18',
  18,
  1,
  CURRENT_DATE + INTERVAL '22 day',
  '08:00:00',
  false,
  '550e8400-e29b-41d4-a716-446655440042'
),
(
  '660e8400-e29b-41d4-a716-446655440903',
  'Dev Seed Open 150 - Round 3',
  'tournament',
  (SELECT id FROM game_formats WHERE name='Stroke Play'),
  '550e8400-e29b-41d4-a716-446655440100',
  'full_18',
  18,
  1,
  CURRENT_DATE + INTERVAL '23 day',
  '08:00:00',
  false,
  '550e8400-e29b-41d4-a716-446655440042'
),
(
  '660e8400-e29b-41d4-a716-446655440904',
  'Dev Seed Open 150 - Round 4',
  'tournament',
  (SELECT id FROM game_formats WHERE name='Stroke Play'),
  '550e8400-e29b-41d4-a716-446655440100',
  'full_18',
  18,
  1,
  CURRENT_DATE + INTERVAL '24 day',
  '08:00:00',
  false,
  '550e8400-e29b-41d4-a716-446655440042'
),
(
  '660e8400-e29b-41d4-a716-446655440905',
  'Dev Seed Open 150 - Round 5',
  'tournament',
  (SELECT id FROM game_formats WHERE name='Stroke Play'),
  '550e8400-e29b-41d4-a716-446655440100',
  'full_18',
  18,
  1,
  CURRENT_DATE + INTERVAL '25 day',
  '08:00:00',
  false,
  '550e8400-e29b-41d4-a716-446655440042'
)
ON CONFLICT (id) DO UPDATE
SET
  name = EXCLUDED.name,
  type = EXCLUDED.type,
  game_format_id = EXCLUDED.game_format_id,
  scorecard_id = EXCLUDED.scorecard_id,
  hole_type = EXCLUDED.hole_type,
  hole_count = EXCLUDED.hole_count,
  starting_hole = EXCLUDED.starting_hole,
  start_date = EXCLUDED.start_date,
  start_time = EXCLUDED.start_time,
  is_complete = EXCLUDED.is_complete,
  created_by = EXCLUDED.created_by;

INSERT INTO tournament_rounds (
  id, tournament_id, round_id, round_number, round_date, is_final_round
) VALUES
(
  '660e8400-e29b-41d4-a716-446655440911',
  '660e8400-e29b-41d4-a716-446655440900',
  '660e8400-e29b-41d4-a716-446655440901',
  1,
  CURRENT_DATE + INTERVAL '21 day',
  false
),
(
  '660e8400-e29b-41d4-a716-446655440912',
  '660e8400-e29b-41d4-a716-446655440900',
  '660e8400-e29b-41d4-a716-446655440902',
  2,
  CURRENT_DATE + INTERVAL '22 day',
  false
),
(
  '660e8400-e29b-41d4-a716-446655440913',
  '660e8400-e29b-41d4-a716-446655440900',
  '660e8400-e29b-41d4-a716-446655440903',
  3,
  CURRENT_DATE + INTERVAL '23 day',
  false
),
(
  '660e8400-e29b-41d4-a716-446655440914',
  '660e8400-e29b-41d4-a716-446655440900',
  '660e8400-e29b-41d4-a716-446655440904',
  4,
  CURRENT_DATE + INTERVAL '24 day',
  false
),
(
  '660e8400-e29b-41d4-a716-446655440915',
  '660e8400-e29b-41d4-a716-446655440900',
  '660e8400-e29b-41d4-a716-446655440905',
  5,
  CURRENT_DATE + INTERVAL '25 day',
  true
)
ON CONFLICT (tournament_id, round_number) DO UPDATE
SET
  round_id = EXCLUDED.round_id,
  round_date = EXCLUDED.round_date,
  is_final_round = EXCLUDED.is_final_round;

-- Ensure each seeded tournament round has all confirmed tournament participants
WITH seeded_rounds AS (
    SELECT tr.round_id
    FROM tournament_rounds tr
    WHERE tr.tournament_id = '660e8400-e29b-41d4-a716-446655440900'
),
confirmed_participants AS (
    SELECT treg.account_id
    FROM tournament_registrations treg
    WHERE
        treg.tournament_id = '660e8400-e29b-41d4-a716-446655440900'
        AND treg.status = 'confirmed'
)
INSERT INTO round_participants (id, round_id, account_id, status)
SELECT
    (
      substr(md5(sr.round_id::text || ':' || cp.account_id::text || ':rp'), 1, 8) || '-' ||
      substr(md5(sr.round_id::text || ':' || cp.account_id::text || ':rp'), 9, 4) || '-' ||
      substr(md5(sr.round_id::text || ':' || cp.account_id::text || ':rp'), 13, 4) || '-' ||
      substr(md5(sr.round_id::text || ':' || cp.account_id::text || ':rp'), 17, 4) || '-' ||
      substr(md5(sr.round_id::text || ':' || cp.account_id::text || ':rp'), 21, 12)
    )::uuid AS id,
    sr.round_id,
    cp.account_id,
    'active'::varchar
FROM seeded_rounds sr
CROSS JOIN confirmed_participants cp
ON CONFLICT (round_id, account_id) DO UPDATE
SET
    status = EXCLUDED.status,
    updated_at = NOW();

-- Seed full scoreboard scores for all confirmed participants in Dev Seed Open 150
DELETE FROM round_scores
WHERE round_id IN (
    SELECT round_id
    FROM tournament_rounds
    WHERE tournament_id = '660e8400-e29b-41d4-a716-446655440900'
);

WITH dev_tournament AS (
    SELECT '660e8400-e29b-41d4-a716-446655440900'::uuid AS tournament_id
),
confirmed AS (
    SELECT tr.account_id
    FROM tournament_registrations tr
    JOIN dev_tournament dt ON dt.tournament_id = tr.tournament_id
    WHERE tr.status = 'confirmed'
),
rounds_in_tournament AS (
    SELECT
        tr.round_id,
        tr.round_number,
        r.scorecard_id
    FROM tournament_rounds tr
    JOIN rounds r ON r.id = tr.round_id
    JOIN dev_tournament dt ON dt.tournament_id = tr.tournament_id
),
holes_in_round AS (
    SELECT
        rt.round_id,
        rt.round_number,
        h.hole_number,
        h.par
    FROM rounds_in_tournament rt
    JOIN scorecard_holes sh ON sh.scorecard_id = rt.scorecard_id
    JOIN holes h ON h.id = sh.hole_id
),
round_progress AS (
    SELECT
        c.account_id,
        rt.round_id,
        rt.round_number,
        CASE
            WHEN rt.round_number = 5
                THEN 9 + (abs(hashtext(c.account_id::text || ':r5')) % 10) -- 9..18
            ELSE 18
        END AS max_hole_seeded
    FROM confirmed c
    CROSS JOIN rounds_in_tournament rt
),
score_rows AS (
    SELECT
        (
          substr(md5(
            c.account_id::text || ':' || hr.round_id::text || ':' || hr.hole_number::text
          ), 1, 8) || '-' ||
          substr(md5(
            c.account_id::text || ':' || hr.round_id::text || ':' || hr.hole_number::text
          ), 9, 4) || '-' ||
          substr(md5(
            c.account_id::text || ':' || hr.round_id::text || ':' || hr.hole_number::text
          ), 13, 4) || '-' ||
          substr(md5(
            c.account_id::text || ':' || hr.round_id::text || ':' || hr.hole_number::text
          ), 17, 4) || '-' ||
          substr(md5(
            c.account_id::text || ':' || hr.round_id::text || ':' || hr.hole_number::text
          ), 21, 12)
        )::uuid AS id,
        hr.round_id,
        c.account_id,
        '550e8400-e29b-41d4-a716-446655440042'::uuid AS entered_by,
        hr.hole_number,
        GREATEST(
            1,
            hr.par + (
                (
                    abs(
                        hashtext(
                            c.account_id::text
                            || ':' || hr.round_id::text
                            || ':' || hr.hole_number::text
                        )
                    ) % 5
                ) - 2
            )
        )::int AS strokes
    FROM confirmed c
    JOIN round_progress rp
      ON rp.account_id = c.account_id
    JOIN holes_in_round hr
      ON hr.round_id = rp.round_id
     AND hr.hole_number <= rp.max_hole_seeded
)
INSERT INTO round_scores (
    id, round_id, account_id, entered_by, hole_number, strokes
)
SELECT
    sr.id, sr.round_id, sr.account_id, sr.entered_by, sr.hole_number, sr.strokes
FROM score_rows sr
ON CONFLICT (round_id, account_id, hole_number) DO UPDATE
SET
    entered_by = EXCLUDED.entered_by,
    strokes = EXCLUDED.strokes;

-- Account Connections
INSERT INTO account_connections (id, account_id, friend_id, status) VALUES
-- John Smith (033) connections
('550e8400-e29b-41d4-a716-446655440159', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440034', 'accepted'), -- Sarah Johnson
('550e8400-e29b-41d4-a716-446655440160', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440035', 'accepted'), -- Mike Wilson
('550e8400-e29b-41d4-a716-446655440161', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440036', 'accepted'), -- Emma Davis
('550e8400-e29b-41d4-a716-446655440162', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440037', 'accepted'), -- David Brown
('550e8400-e29b-41d4-a716-446655440163', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440038', 'accepted'), -- Lisa Garcia

-- Sarah Johnson (034) connections
('550e8400-e29b-41d4-a716-446655440164', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440033', 'accepted'), -- John Smith
('550e8400-e29b-41d4-a716-446655440165', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440036', 'accepted'), -- Emma Davis
('550e8400-e29b-41d4-a716-446655440166', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440038', 'accepted'), -- Lisa Garcia
('550e8400-e29b-41d4-a716-446655440167', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440040', 'accepted'), -- Jennifer Taylor
('550e8400-e29b-41d4-a716-446655440168', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440043', 'accepted'), -- Maria Rodriguez

-- Mike Wilson (035) connections
('550e8400-e29b-41d4-a716-446655440169', '550e8400-e29b-41d4-a716-446655440035', '550e8400-e29b-41d4-a716-446655440033', 'accepted'), -- John Smith
('550e8400-e29b-41d4-a716-446655440170', '550e8400-e29b-41d4-a716-446655440035', '550e8400-e29b-41d4-a716-446655440037', 'accepted'), -- David Brown
('550e8400-e29b-41d4-a716-446655440171', '550e8400-e29b-41d4-a716-446655440035', '550e8400-e29b-41d4-a716-446655440039', 'accepted'), -- Robert Miller
('550e8400-e29b-41d4-a716-446655440172', '550e8400-e29b-41d4-a716-446655440035', '550e8400-e29b-41d4-a716-446655440041', 'accepted'), -- James Anderson
('550e8400-e29b-41d4-a716-446655440173', '550e8400-e29b-41d4-a716-446655440035', '550e8400-e29b-41d4-a716-446655440044', 'accepted'), -- Michael Thompson

-- Emma Davis (036) connections
('550e8400-e29b-41d4-a716-446655440174', '550e8400-e29b-41d4-a716-446655440036', '550e8400-e29b-41d4-a716-446655440033', 'accepted'), -- John Smith
('550e8400-e29b-41d4-a716-446655440175', '550e8400-e29b-41d4-a716-446655440036', '550e8400-e29b-41d4-a716-446655440034', 'accepted'), -- Sarah Johnson
('550e8400-e29b-41d4-a716-446655440176', '550e8400-e29b-41d4-a716-446655440036', '550e8400-e29b-41d4-a716-446655440038', 'accepted'), -- Lisa Garcia
('550e8400-e29b-41d4-a716-446655440177', '550e8400-e29b-41d4-a716-446655440036', '550e8400-e29b-41d4-a716-446655440040', 'accepted'), -- Jennifer Taylor
('550e8400-e29b-41d4-a716-446655440178', '550e8400-e29b-41d4-a716-446655440036', '550e8400-e29b-41d4-a716-446655440046', 'accepted'), -- Sarah Kim

-- David Brown (037) connections
('550e8400-e29b-41d4-a716-446655440179', '550e8400-e29b-41d4-a716-446655440037', '550e8400-e29b-41d4-a716-446655440033', 'accepted'), -- John Smith
('550e8400-e29b-41d4-a716-446655440180', '550e8400-e29b-41d4-a716-446655440037', '550e8400-e29b-41d4-a716-446655440035', 'accepted'), -- Mike Wilson
('550e8400-e29b-41d4-a716-446655440181', '550e8400-e29b-41d4-a716-446655440037', '550e8400-e29b-41d4-a716-446655440039', 'accepted'), -- Robert Miller
('550e8400-e29b-41d4-a716-446655440182', '550e8400-e29b-41d4-a716-446655440037', '550e8400-e29b-41d4-a716-446655440041', 'accepted'), -- James Anderson
('550e8400-e29b-41d4-a716-446655440183', '550e8400-e29b-41d4-a716-446655440037', '550e8400-e29b-41d4-a716-446655440044', 'accepted'), -- Michael Thompson

-- Lisa Garcia (038) connections
('550e8400-e29b-41d4-a716-446655440184', '550e8400-e29b-41d4-a716-446655440038', '550e8400-e29b-41d4-a716-446655440033', 'accepted'), -- John Smith
('550e8400-e29b-41d4-a716-446655440185', '550e8400-e29b-41d4-a716-446655440038', '550e8400-e29b-41d4-a716-446655440034', 'accepted'), -- Sarah Johnson
('550e8400-e29b-41d4-a716-446655440186', '550e8400-e29b-41d4-a716-446655440038', '550e8400-e29b-41d4-a716-446655440036', 'accepted'), -- Emma Davis
('550e8400-e29b-41d4-a716-446655440187', '550e8400-e29b-41d4-a716-446655440038', '550e8400-e29b-41d4-a716-446655440040', 'accepted'), -- Jennifer Taylor
('550e8400-e29b-41d4-a716-446655440188', '550e8400-e29b-41d4-a716-446655440038', '550e8400-e29b-41d4-a716-446655440043', 'accepted'), -- Maria Rodriguez

-- Robert Miller (039) connections
('550e8400-e29b-41d4-a716-446655440189', '550e8400-e29b-41d4-a716-446655440039', '550e8400-e29b-41d4-a716-446655440035', 'accepted'), -- Mike Wilson
('550e8400-e29b-41d4-a716-446655440190', '550e8400-e29b-41d4-a716-446655440039', '550e8400-e29b-41d4-a716-446655440037', 'accepted'), -- David Brown
('550e8400-e29b-41d4-a716-446655440191', '550e8400-e29b-41d4-a716-446655440039', '550e8400-e29b-41d4-a716-446655440041', 'accepted'), -- James Anderson
('550e8400-e29b-41d4-a716-446655440192', '550e8400-e29b-41d4-a716-446655440039', '550e8400-e29b-41d4-a716-446655440044', 'accepted'), -- Michael Thompson
('550e8400-e29b-41d4-a716-446655440193', '550e8400-e29b-41d4-a716-446655440039', '550e8400-e29b-41d4-a716-446655440045', 'accepted'), -- Alex Chen

-- Jennifer Taylor (040) connections
('550e8400-e29b-41d4-a716-446655440194', '550e8400-e29b-41d4-a716-446655440040', '550e8400-e29b-41d4-a716-446655440034', 'accepted'), -- Sarah Johnson
('550e8400-e29b-41d4-a716-446655440195', '550e8400-e29b-41d4-a716-446655440040', '550e8400-e29b-41d4-a716-446655440036', 'accepted'), -- Emma Davis
('550e8400-e29b-41d4-a716-446655440196', '550e8400-e29b-41d4-a716-446655440040', '550e8400-e29b-41d4-a716-446655440038', 'accepted'), -- Lisa Garcia
('550e8400-e29b-41d4-a716-446655440197', '550e8400-e29b-41d4-a716-446655440040', '550e8400-e29b-41d4-a716-446655440043', 'accepted'), -- Maria Rodriguez
('550e8400-e29b-41d4-a716-446655440198', '550e8400-e29b-41d4-a716-446655440040', '550e8400-e29b-41d4-a716-446655440046', 'accepted'), -- Sarah Kim

-- James Anderson (041) connections
('550e8400-e29b-41d4-a716-446655440199', '550e8400-e29b-41d4-a716-446655440041', '550e8400-e29b-41d4-a716-446655440035', 'accepted'), -- Mike Wilson
('550e8400-e29b-41d4-a716-446655440200', '550e8400-e29b-41d4-a716-446655440041', '550e8400-e29b-41d4-a716-446655440037', 'accepted'), -- David Brown
('550e8400-e29b-41d4-a716-446655440201', '550e8400-e29b-41d4-a716-446655440041', '550e8400-e29b-41d4-a716-446655440039', 'accepted'), -- Robert Miller
('550e8400-e29b-41d4-a716-446655440202', '550e8400-e29b-41d4-a716-446655440041', '550e8400-e29b-41d4-a716-446655440044', 'accepted'), -- Michael Thompson
('550e8400-e29b-41d4-a716-446655440203', '550e8400-e29b-41d4-a716-446655440041', '550e8400-e29b-41d4-a716-446655440045', 'accepted'), -- Alex Chen

-- Maria Rodriguez (043) connections
('550e8400-e29b-41d4-a716-446655440204', '550e8400-e29b-41d4-a716-446655440043', '550e8400-e29b-41d4-a716-446655440034', 'accepted'), -- Sarah Johnson
('550e8400-e29b-41d4-a716-446655440205', '550e8400-e29b-41d4-a716-446655440043', '550e8400-e29b-41d4-a716-446655440038', 'accepted'), -- Lisa Garcia
('550e8400-e29b-41d4-a716-446655440206', '550e8400-e29b-41d4-a716-446655440043', '550e8400-e29b-41d4-a716-446655440040', 'accepted'), -- Jennifer Taylor
('550e8400-e29b-41d4-a716-446655440207', '550e8400-e29b-41d4-a716-446655440043', '550e8400-e29b-41d4-a716-446655440044', 'accepted'), -- Michael Thompson
('550e8400-e29b-41d4-a716-446655440208', '550e8400-e29b-41d4-a716-446655440043', '550e8400-e29b-41d4-a716-446655440046', 'accepted'), -- Sarah Kim

-- Michael Thompson (044) connections
('550e8400-e29b-41d4-a716-446655440209', '550e8400-e29b-41d4-a716-446655440044', '550e8400-e29b-41d4-a716-446655440035', 'accepted'), -- Mike Wilson
('550e8400-e29b-41d4-a716-446655440210', '550e8400-e29b-41d4-a716-446655440044', '550e8400-e29b-41d4-a716-446655440037', 'accepted'), -- David Brown
('550e8400-e29b-41d4-a716-446655440211', '550e8400-e29b-41d4-a716-446655440044', '550e8400-e29b-41d4-a716-446655440039', 'accepted'), -- Robert Miller
('550e8400-e29b-41d4-a716-446655440212', '550e8400-e29b-41d4-a716-446655440044', '550e8400-e29b-41d4-a716-446655440041', 'accepted'), -- James Anderson
('550e8400-e29b-41d4-a716-446655440213', '550e8400-e29b-41d4-a716-446655440044', '550e8400-e29b-41d4-a716-446655440043', 'accepted'), -- Maria Rodriguez

-- Alex Chen (045) connections
('550e8400-e29b-41d4-a716-446655440214', '550e8400-e29b-41d4-a716-446655440045', '550e8400-e29b-41d4-a716-446655440039', 'accepted'), -- Robert Miller
('550e8400-e29b-41d4-a716-446655440215', '550e8400-e29b-41d4-a716-446655440045', '550e8400-e29b-41d4-a716-446655440041', 'accepted'), -- James Anderson
('550e8400-e29b-41d4-a716-446655440216', '550e8400-e29b-41d4-a716-446655440045', '550e8400-e29b-41d4-a716-446655440044', 'accepted'), -- Michael Thompson
('550e8400-e29b-41d4-a716-446655440217', '550e8400-e29b-41d4-a716-446655440045', '550e8400-e29b-41d4-a716-446655440046', 'accepted'), -- Sarah Kim
('550e8400-e29b-41d4-a716-446655440218', '550e8400-e29b-41d4-a716-446655440045', '550e8400-e29b-41d4-a716-446655440033', 'accepted'), -- John Smith

-- Sarah Kim (046) connections
('550e8400-e29b-41d4-a716-446655440219', '550e8400-e29b-41d4-a716-446655440046', '550e8400-e29b-41d4-a716-446655440036', 'accepted'), -- Emma Davis
('550e8400-e29b-41d4-a716-446655440220', '550e8400-e29b-41d4-a716-446655440046', '550e8400-e29b-41d4-a716-446655440040', 'accepted'), -- Jennifer Taylor
('550e8400-e29b-41d4-a716-446655440221', '550e8400-e29b-41d4-a716-446655440046', '550e8400-e29b-41d4-a716-446655440043', 'accepted'), -- Maria Rodriguez
('550e8400-e29b-41d4-a716-446655440222', '550e8400-e29b-41d4-a716-446655440046', '550e8400-e29b-41d4-a716-446655440045', 'accepted'), -- Alex Chen
('550e8400-e29b-41d4-a716-446655440223', '550e8400-e29b-41d4-a716-446655440046', '550e8400-e29b-41d4-a716-446655440038', 'accepted') ON CONFLICT DO NOTHING; -- Lisa Garcia

-- Leaderboards
INSERT INTO leaderboards (id, name, description, type, start_date, end_date, is_active) VALUES
('550e8400-e29b-41d4-a716-446655440170', 'Monthly Challenge', 'Monthly leaderboard for all players', 'global', '2024-01-01', '2024-01-31', true),
('550e8400-e29b-41d4-a716-446655440171', 'Global Handicap Challenge', 'Global leaderboard based on handicap improvement', 'global', '2024-01-01', '2024-12-31', true),
('550e8400-e29b-41d4-a716-446655440172', 'Weekly Tournament', 'Weekly leaderboard for all players', 'global', '2024-01-22', '2024-01-28', true) ON CONFLICT DO NOTHING;

-- Leaderboard Entries
INSERT INTO leaderboard_entries (id, leaderboard_id, account_id, score, position) VALUES
('550e8400-e29b-41d4-a716-446655440173', '550e8400-e29b-41d4-a716-446655440170', '550e8400-e29b-41d4-a716-446655440034', 72, 1),
('550e8400-e29b-41d4-a716-446655440174', '550e8400-e29b-41d4-a716-446655440170', '550e8400-e29b-41d4-a716-446655440033', 78, 2),
('550e8400-e29b-41d4-a716-446655440175', '550e8400-e29b-41d4-a716-446655440170', '550e8400-e29b-41d4-a716-446655440038', 85, 3),
('550e8400-e29b-41d4-a716-446655440176', '550e8400-e29b-41d4-a716-446655440171', '550e8400-e29b-41d4-a716-446655440036', 2.1, 1),
('550e8400-e29b-41d4-a716-446655440177', '550e8400-e29b-41d4-a716-446655440171', '550e8400-e29b-41d4-a716-446655440034', 1.8, 2),
('550e8400-e29b-41d4-a716-446655440178', '550e8400-e29b-41d4-a716-446655440171', '550e8400-e29b-41d4-a716-446655440033', 1.2, 3) ON CONFLICT DO NOTHING;

INSERT INTO settings (entity_type, entity_id, setting_key, setting_value, category, description, is_public)
VALUES (
  'round',
  '550e8400-e29b-41d4-a716-446655440118',
  'round_settings',
  '{"penalties":{"max_score_per_hole":"double_par"}}',
  'general',
  'Per-round overrides for Saturday Morning Round',
  false
) ON CONFLICT DO NOTHING;

-- Equipment
INSERT INTO equipment (id, account_id, name, type, brand, model, specifications, is_active) VALUES
('550e8400-e29b-41d4-a716-446655440179', '550e8400-e29b-41d4-a716-446655440033', 'TaylorMade Stealth Driver', 'driver', 'TaylorMade', 'Stealth', '{"loft": "10.5", "shaft": "Stiff", "length": "45.5"}', true),
('550e8400-e29b-41d4-a716-446655440180', '550e8400-e29b-41d4-a716-446655440033', 'Titleist T200 Irons', 'iron', 'Titleist', 'T200', '{"set": "4-PW", "shaft": "Dynamic Gold", "lie": "Standard"}', true),
('550e8400-e29b-41d4-a716-446655440181', '550e8400-e29b-41d4-a716-446655440033', 'Vokey SM9 Wedge', 'wedge', 'Titleist', 'SM9', '{"loft": "56", "bounce": "10", "grind": "S"}', true),
('550e8400-e29b-41d4-a716-446655440182', '550e8400-e29b-41d4-a716-446655440033', 'Scotty Cameron Putter', 'putter', 'Scotty Cameron', 'Special Select', '{"model": "Newport 2", "length": "34", "weight": "350g"}', true),
('550e8400-e29b-41d4-a716-446655440183', '550e8400-e29b-41d4-a716-446655440034', 'Callaway Rogue Driver', 'driver', 'Callaway', 'Rogue ST', '{"loft": "9", "shaft": "Regular", "length": "45.75"}', true),
('550e8400-e29b-41d4-a716-446655440184', '550e8400-e29b-41d4-a716-446655440034', 'Mizuno JPX 921 Irons', 'iron', 'Mizuno', 'JPX 921', '{"set": "5-PW", "shaft": "Nippon", "lie": "Upright"}', true),
('550e8400-e29b-41d4-a716-446655440185', '550e8400-e29b-41d4-a716-446655440034', 'Cleveland RTX Wedge', 'wedge', 'Cleveland', 'RTX ZipCore', '{"loft": "60", "bounce": "8", "grind": "Full"}', true),
('550e8400-e29b-41d4-a716-446655440186', '550e8400-e29b-41d4-a716-446655440034', 'Odyssey Putter', 'putter', 'Odyssey', 'White Hot OG', '{"model": "7S", "length": "33", "weight": "360g"}', true) ON CONFLICT DO NOTHING;

-- Media
INSERT INTO media (id, file_name, file_url, thumbnail_url, alt_text, caption, media_type, file_size_bytes, file_format, mime_type, storage_provider, checksum, is_active, uploaded_by) VALUES
('550e8400-e29b-41d4-a716-446655440187', 'golf_hole_1.jpg', 'https://storage.example.com/images/golf_hole_1.jpg', 'https://storage.example.com/thumbs/golf_hole_1_thumb.jpg', 'Golf Hole 1', 'Beautiful opening hole', 'photo', 2048576, 'jpg', 'image/jpeg', 'aws_s3', 'abc123def456', true, '550e8400-e29b-41d4-a716-446655440042'),
('550e8400-e29b-41d4-a716-446655440188', 'golf_hole_5.jpg', 'https://storage.example.com/images/golf_hole_5.jpg', 'https://storage.example.com/thumbs/golf_hole_5_thumb.jpg', 'Golf Hole 5', 'Signature island green hole', 'photo', 1876543, 'jpg', 'image/jpeg', 'aws_s3', 'def456ghi789', true, '550e8400-e29b-41d4-a716-446655440042'),
('550e8400-e29b-41d4-a716-446655440189', 'golf_course_1.jpg', 'https://storage.example.com/images/golf_course_1.jpg', 'https://storage.example.com/thumbs/golf_course_1_thumb.jpg', 'Golf Course', 'Beautiful golf course views', 'photo', 2234567, 'jpg', 'image/jpeg', 'aws_s3', 'ghi789jkl012', true, '550e8400-e29b-41d4-a716-446655440042'),
('550e8400-e29b-41d4-a716-446655440190', 'john_smith_round.mp4', 'https://storage.example.com/videos/john_smith_round.mp4', 'https://storage.example.com/thumbs/john_smith_round_thumb.jpg', 'John Smith Golf Round', 'John Smith playing golf', 'video', 52428800, 'mp4', 'video/mp4', 'aws_s3', 'jkl012mno345', true, '550e8400-e29b-41d4-a716-446655440033'),
('550e8400-e29b-41d4-a716-446655440191', 'sarah_johnson_putt.jpg', 'https://storage.example.com/images/sarah_johnson_putt.jpg', 'https://storage.example.com/thumbs/sarah_johnson_putt_thumb.jpg', 'Sarah Johnson Putting', 'Sarah Johnson making a putt', 'photo', 1567890, 'jpg', 'image/jpeg', 'aws_s3', 'mno345pqr678', true, '550e8400-e29b-41d4-a716-446655440034') ON CONFLICT DO NOTHING;

-- Gallery
INSERT INTO gallery (id, media_id, category, tags, is_primary, is_featured, priority, is_public, is_active) VALUES
('550e8400-e29b-41d4-a716-446655440192', '550e8400-e29b-41d4-a716-446655440187', 'hole_view', '["hole1", "opening", "water"]', true, true, 1, true, true),
('550e8400-e29b-41d4-a716-446655440193', '550e8400-e29b-41d4-a716-446655440188', 'hole_view', '["hole5", "island", "signature"]', false, true, 2, true, true),
('550e8400-e29b-41d4-a716-446655440194', '550e8400-e29b-41d4-a716-446655440189', 'general', '["scenic", "course"]', true, true, 1, true, true) ON CONFLICT DO NOTHING;

-- Account Gallery
INSERT INTO account_gallery (id, account_id, media_id, album_name, is_public, is_active) VALUES
('550e8400-e29b-41d4-a716-446655440195', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440190', 'My Golf Rounds', false, true),
('550e8400-e29b-41d4-a716-446655440196', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440191', 'Golf Highlights', true, true) ON CONFLICT DO NOTHING;

-- Payments
INSERT INTO payments (id, reference, gateway_id, amount, currency, status, method, gateway_transaction_id, gateway_response, paid_at, metadata) VALUES
('550e8400-e29b-41d4-a716-446655440197', 'PAY_20240115_001', '550e8400-e29b-41d4-a716-446655440028', 150.00, 'NGN', 'completed', 'card', 'paystack_txn_123456', '{"status": "success", "reference": "paystack_ref_123"}', '2024-01-15 10:30:00+01', '{"round_id": "550e8400-e29b-41d4-a716-446655440118"}'),
('550e8400-e29b-41d4-a716-446655440198', 'PAY_20240120_002', '550e8400-e29b-41d4-a716-446655440028', 175.00, 'NGN', 'completed', 'card', 'paystack_txn_123457', '{"status": "success", "reference": "paystack_ref_124"}', '2024-01-20 14:15:00+01', '{"round_id": "550e8400-e29b-41d4-a716-446655440119"}'),
('550e8400-e29b-41d4-a716-446655440199', 'PAY_20240125_003', '550e8400-e29b-41d4-a716-446655440029', 200.00, 'NGN', 'completed', 'bank', 'flutterwave_txn_789012', '{"status": "success", "reference": "flutterwave_ref_456"}', '2024-01-25 09:45:00+01', '{"round_id": "550e8400-e29b-41d4-a716-446655440121"}'),
('550e8400-e29b-41d4-a716-446655440200', 'PAY_20240128_004', '550e8400-e29b-41d4-a716-446655440030', 120.00, 'NGN', 'completed', 'card', 'stripe_txn_345678', '{"status": "succeeded", "reference": "stripe_ref_789"}', '2024-01-28 16:20:00+01', '{"round_id": "550e8400-e29b-41d4-a716-446655440122"}') ON CONFLICT DO NOTHING;

-- Payment Webhooks
INSERT INTO payment_webhooks (id, payment_id, gateway_id, reference, event_type, processed, processed_at) VALUES
('550e8400-e29b-41d4-a716-446655440201', '550e8400-e29b-41d4-a716-446655440197', '550e8400-e29b-41d4-a716-446655440028', 'PAY_20240115_001', 'charge.success', true, '2024-01-15 10:31:00+01'),
('550e8400-e29b-41d4-a716-446655440202', '550e8400-e29b-41d4-a716-446655440198', '550e8400-e29b-41d4-a716-446655440028', 'PAY_20240120_002', 'charge.success', true, '2024-01-20 14:16:00+01'),
('550e8400-e29b-41d4-a716-446655440203', '550e8400-e29b-41d4-a716-446655440199', '550e8400-e29b-41d4-a716-446655440029', 'PAY_20240125_003', 'charge.success', true, '2024-01-25 09:46:00+01'),
('550e8400-e29b-41d4-a716-446655440204', '550e8400-e29b-41d4-a716-446655440200', '550e8400-e29b-41d4-a716-446655440030', 'PAY_20240128_004', 'payment_intent.succeeded', true, '2024-01-28 16:21:00+01') ON CONFLICT DO NOTHING;

-- Tee Times
INSERT INTO tee_times (id, tee_date, tee_time, duration_minutes, time_slot, max_players, current_players, member_base_price, non_member_base_price, discount_percentage, final_price, is_available, is_cancelled, notes) VALUES
('550e8400-e29b-41d4-a716-446655440205', '2025-10-30', '08:00:00', 15, 'morning', 4, 2, 1000.00, 10000.00, 0.00, NULL, true, false, 'Morning tee time'),
('550e8400-e29b-41d4-a716-446655440206', '2025-10-30', '10:30:00', 15, 'morning', 4, 0, 1000.00, 10000.00, 10.00, NULL, true, false, 'Mid-morning with discount'),
('550e8400-e29b-41d4-a716-446655440207', '2025-10-30', '14:00:00', 15, 'afternoon', 4, 4, 1000.00, 10000.00, 0.00, NULL, false, false, 'Afternoon tee time - fully booked'),
('550e8400-e29b-41d4-a716-446655440208', '2025-10-31', '09:00:00', 15, 'morning', 4, 1, 1000.00, 10000.00, 0.00, NULL, true, false, 'Morning tee time'),
('550e8400-e29b-41d4-a716-446655440209', '2025-10-31', '11:30:00', 15, 'morning', 4, 0, 1000.00, 10000.00, 15.00, NULL, true, false, 'Mid-morning with discount'),
('550e8400-e29b-41d4-a716-446655440210', '2025-11-01', '07:30:00', 15, 'morning', 4, 0, 1000.00, 10000.00, 20.00, NULL, true, false, 'Early bird special'),
('550e8400-e29b-41d4-a716-446655440211', '2025-11-01', '16:00:00', 15, 'afternoon', 4, 0, 1000.00, 10000.00, 25.00, NULL, true, false, 'Twilight special'),
('550e8400-e29b-41d4-a716-446655440212', '2025-11-02', '08:30:00', 15, 'morning', 4, 0, 1000.00, 10000.00, 0.00, NULL, true, false, 'Morning tee time'),
('550e8400-e29b-41d4-a716-446655440213', '2025-11-03', '09:15:00', 15, 'morning', 4, 0, 1000.00, 10000.00, 0.00, NULL, true, false, 'Morning tee time'),
('550e8400-e29b-41d4-a716-446655440214', '2025-11-04', '10:00:00', 15, 'morning', 4, 0, 1000.00, 10000.00, 10.00, NULL, true, false, 'Morning tee time') ON CONFLICT DO NOTHING;

-- Tee Time Bookings
INSERT INTO tee_time_bookings (id, tee_time_id, account_id, booking_reference, booking_date, players_count, total_price, price_per_player, booking_status, payment_id, special_requests, cancellation_reason, cancelled_at, refund_amount) VALUES
('550e8400-e29b-41d4-a716-446655440215', '550e8400-e29b-41d4-a716-446655440205', '550e8400-e29b-41d4-a716-446655440033', 'JOH20240201A', '2024-01-30 15:30:00+01', 2, 300.00, 150.00, 'confirmed', '550e8400-e29b-41d4-a716-446655440197', 'Please provide cart', null, null, null),
('550e8400-e29b-41d4-a716-446655440216', '550e8400-e29b-41d4-a716-446655440205', '550e8400-e29b-41d4-a716-446655440034', 'SAR20240201B', '2024-01-30 16:00:00+01', 1, 150.00, 150.00, 'confirmed', '550e8400-e29b-41d4-a716-446655440198', null, null, null, null),
('550e8400-e29b-41d4-a716-446655440217', '550e8400-e29b-41d4-a716-446655440207', '550e8400-e29b-41d4-a716-446655440035', 'MIK20240201C', '2024-01-30 17:00:00+01', 4, 600.00, 150.00, 'confirmed', '550e8400-e29b-41d4-a716-446655440199', 'Group booking for corporate event', null, null, null),
('550e8400-e29b-41d4-a716-446655440218', '550e8400-e29b-41d4-a716-446655440208', '550e8400-e29b-41d4-a716-446655440036', 'EMA20240202A', '2024-01-31 10:00:00+01', 1, 175.00, 175.00, 'confirmed', '550e8400-e29b-41d4-a716-446655440200', null, null, null, null),
('550e8400-e29b-41d4-a716-446655440219', '550e8400-e29b-41d4-a716-446655440210', '550e8400-e29b-41d4-a716-446655440037', 'DAV20240203A', '2024-02-01 08:00:00+01', 2, 240.00, 120.00, 'confirmed', null, 'Early morning round', null, null, null),
('550e8400-e29b-41d4-a716-446655440220', '550e8400-e29b-41d4-a716-446655440211', '550e8400-e29b-41d4-a716-446655440038', 'LIS20240203B', '2024-02-01 14:00:00+01', 1, 112.50, 112.50, 'cancelled', null, null, 'Weather concerns', '2024-02-02 10:00:00+01', 112.50) ON CONFLICT DO NOTHING;

-- Account Memberships
INSERT INTO account_memberships (id, account_id, membership_plan_id, membership_number, status, start_date, end_date, renewal_date, auto_renewal, payment_id) VALUES
('550e8400-e29b-41d4-a716-446655440225', '550e8400-e29b-41d4-a716-446655440033', '550e8400-e29b-41d4-a716-446655440221', 'JOHABC123', 'active', '2024-01-01', '2024-12-31', '2024-12-01', true, '550e8400-e29b-41d4-a716-446655440197'),
('550e8400-e29b-41d4-a716-446655440226', '550e8400-e29b-41d4-a716-446655440034', '550e8400-e29b-41d4-a716-446655440222', 'SARXYZ789', 'active', '2024-01-15', '2024-02-15', '2024-02-01', false, '550e8400-e29b-41d4-a716-446655440198'),
('550e8400-e29b-41d4-a716-446655440227', '550e8400-e29b-41d4-a716-446655440036', '550e8400-e29b-41d4-a716-446655440223', 'EMADEF456', 'active', '2024-01-01', '2024-12-31', '2024-12-01', true, '550e8400-e29b-41d4-a716-446655440200'),
('550e8400-e29b-41d4-a716-446655440228', '550e8400-e29b-41d4-a716-446655440037', '550e8400-e29b-41d4-a716-446655440224', 'DAVGHI789', 'active', '2024-01-01', '2024-12-31', '2024-12-01', true, null) ON CONFLICT DO NOTHING;

INSERT INTO practice_sessions (id, account_id, session_date, practice_type, duration_minutes, notes) VALUES
('550e8400-e29b-41d4-a716-446655440229', '550e8400-e29b-41d4-a716-446655440033', '2024-01-10', 'driving_range', 60, 'Working on driver swing'),
('550e8400-e29b-41d4-a716-446655440230', '550e8400-e29b-41d4-a716-446655440033', '2024-01-12', 'putting_green', 45, 'Putting practice for upcoming round'),
('550e8400-e29b-41d4-a716-446655440231', '550e8400-e29b-41d4-a716-446655440034', '2024-01-14', 'short_game', 90, 'Chipping and pitching practice'),
('550e8400-e29b-41d4-a716-446655440232', '550e8400-e29b-41d4-a716-446655440035', '2024-01-18', 'full_round', 240, 'Practice round for tournament preparation'),
('550e8400-e29b-41d4-a716-446655440233', '550e8400-e29b-41d4-a716-446655440036', '2024-01-20', 'driving_range', 75, 'Working on iron shots') ON CONFLICT DO NOTHING;

-- Keep registration roles table in sync for seeded data.
INSERT INTO tournament_registration_roles (
  registration_id, tournament_id, account_id, role, is_active
)
SELECT
  tr.id,
  tr.tournament_id,
  tr.account_id,
  COALESCE(tr.registration_role, 'player'),
  true
FROM tournament_registrations tr
ON CONFLICT (registration_id, role)
DO UPDATE SET
  is_active = true,
  updated_at = NOW();

END IF;
END $$;
