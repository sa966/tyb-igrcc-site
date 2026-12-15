CREATE TABLE clubs (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    name VARCHAR(255) NOT NULL,
    description TEXT,
    location VARCHAR(255),
    website_url VARCHAR(255),
    contact_email VARCHAR(255),
    contact_phone VARCHAR(50),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE accounts (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    title VARCHAR(100),
    first_name VARCHAR(100) NOT NULL,
    middle_name VARCHAR(100),
    last_name VARCHAR(100) NOT NULL,
    gender VARCHAR(10), -- 'male', 'female', 'other'
    date_of_birth DATE,
    profile_image_url TEXT,
    email VARCHAR(255) UNIQUE,
    username VARCHAR(50) UNIQUE,
    password_hash VARCHAR(255),
    tybid VARCHAR(20) UNIQUE,
    -- One permanent membership number per person, kept across years
    -- (account_memberships.membership_number is a copy of it).
    membership_number VARCHAR(20) UNIQUE,
    -- Opaque id for public pages; the TYBID is never shown publicly.
    public_id UUID NOT NULL UNIQUE DEFAULT (gen_random_uuid()),
    phone_number VARCHAR(50) UNIQUE,
    account_type VARCHAR(20) DEFAULT 'golfer' CHECK (account_type IN ('golfer', 'staff', 'starter', 'marshal', 'admin', 'dev', 'guest')), -- keep this list in sync with AccountService.ALLOWED_ACCOUNT_TYPES in src/modules/account/service.py
    address JSONB, -- {"street": "", "city": "", "state": "", "zip": "", "country": ""}
    is_active BOOLEAN DEFAULT true,
    is_verified BOOLEAN DEFAULT false,
    is_guest BOOLEAN DEFAULT false,
    membership_sync_completed BOOLEAN DEFAULT false,
    membership_synced_at TIMESTAMP WITH TIME ZONE,
    -- In-app account deletion: deactivated at deletion_requested_at, personal
    -- data anonymised by the daily worker 30 days later (anonymized_at).
    deletion_requested_at TIMESTAMP WITH TIME ZONE,
    anonymized_at TIMESTAMP WITH TIME ZONE,
    -- When the member ticked "I agree" to the terms/privacy/club rules at sign-up.
    accepted_terms_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    -- Family member / colleague of a main member (ID TYB/A189/1); see member_change_requests.
    primary_account_id UUID REFERENCES accounts(id) ON DELETE SET NULL,
    member_relationship VARCHAR(40),
    -- Staff locked this member's repository profile (no updates from the public page).
    repository_locked BOOLEAN NOT NULL DEFAULT false,
    -- Staff-approved correction of when the member joined (else the first membership year).
    joined_date DATE
);

CREATE INDEX idx_accounts_deletion_due ON accounts(deletion_requested_at) WHERE deletion_requested_at IS NOT NULL AND anonymized_at IS NULL;

CREATE TABLE golfers (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    handicap DECIMAL(4,1) DEFAULT 0.0,
    playing_hcp DECIMAL(4,1) DEFAULT 0.0,
    club_id UUID,
    -- When/how the player's handicap was confirmed (NULL = never confirmed,
    -- so the profile-completion prompt asks for it once).
    handicap_confirmed_at TIMESTAMP WITH TIME ZONE,
    handicap_source VARCHAR(20),
    profile_prompt_snoozed_until TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(account_id),
    CONSTRAINT chk_golfers_handicap_source CHECK (handicap_source IS NULL OR handicap_source IN ('self_declared', 'staff', 'request_approved', 'beginner_default'))
);

-- TYBID sign-in matches case/space/slash/dash-insensitively.
CREATE INDEX idx_accounts_tybid_normalized ON accounts ((UPPER(REGEXP_REPLACE(tybid, '[[:space:]/-]+', '', 'g')))) WHERE tybid IS NOT NULL;

-- A golfer asking staff to change their handicap index. Players can't edit
-- golfers.handicap themselves; approving a request is what changes it.
CREATE TABLE handicap_change_requests (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    current_handicap NUMERIC(4,1),
    requested_handicap NUMERIC(4,1) NOT NULL,
    reason TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    reviewed_by UUID REFERENCES accounts(id) ON DELETE SET NULL,
    reviewed_at TIMESTAMP WITH TIME ZONE,
    review_note TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_handicap_change_requests_status CHECK (status IN ('pending', 'approved', 'rejected')),
    CONSTRAINT chk_handicap_change_requests_range CHECK (requested_handicap >= -10 AND requested_handicap <= 54)
);

CREATE INDEX idx_handicap_change_requests_account_id ON handicap_change_requests(account_id);
CREATE INDEX idx_handicap_change_requests_status ON handicap_change_requests(status);
CREATE UNIQUE INDEX uq_handicap_change_requests_one_pending ON handicap_change_requests(account_id) WHERE status = 'pending';

CREATE TABLE features (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    name VARCHAR(100) NOT NULL, -- 'Driving Range', 'Putting Green', etc.
    description TEXT,
    category VARCHAR(50) NOT NULL, -- 'practice', 'facilities', 'services', 'premium'
    is_active BOOLEAN DEFAULT true,
    is_available BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE amenities (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    name VARCHAR(100) NOT NULL, -- 'Driving Range', 'Putting Green', etc.
    description TEXT,
    category VARCHAR(50) NOT NULL, -- 'practice', 'facilities', 'services', 'premium'
    is_active BOOLEAN DEFAULT true,
    is_available BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE payment_gateways (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    name VARCHAR(100) NOT NULL, -- 'paystack', 'flutterwave', 'stripe', 'paypal', etc
    description TEXT,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE payment_types (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    name VARCHAR(100) NOT NULL UNIQUE,
    code VARCHAR(50) NOT NULL UNIQUE, -- e.g., 'membership', 'tee_time', 'donation', 'tournament', 'manual', 'general'
    description TEXT,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE payments (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    reference VARCHAR(100) UNIQUE NOT NULL,
    gateway_id UUID NOT NULL REFERENCES payment_gateways(id) ON DELETE CASCADE,
    amount DECIMAL(10,2) NOT NULL,
    currency VARCHAR(3) DEFAULT 'NGN',
    status VARCHAR(20) DEFAULT 'pending', -- 'pending', 'processing', 'completed'
    method VARCHAR(50), -- 'card', 'bank', 'cash', 'ussd'
    payment_type_id UUID REFERENCES payment_types(id) ON DELETE SET NULL,
    is_manual BOOLEAN DEFAULT false,
    gateway_transaction_id VARCHAR(255),
    gateway_response JSONB,
    authorization_url TEXT,
    access_code VARCHAR(100),
    paid_at TIMESTAMP WITH TIME ZONE,
    metadata JSONB,
    notes TEXT,
    qr_code TEXT,
    created_by UUID REFERENCES accounts(id),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE payment_webhooks (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    payment_id UUID REFERENCES payments(id) ON DELETE CASCADE,
    gateway_id UUID NOT NULL REFERENCES payment_gateways(id) ON DELETE CASCADE,
    reference VARCHAR(100) NOT NULL,
    event_type VARCHAR(100) NOT NULL,
    processed BOOLEAN DEFAULT false,
    processed_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE apple_notification_events (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    notification_uuid VARCHAR(255) NOT NULL UNIQUE,
    notification_type VARCHAR(100),
    subtype VARCHAR(100),
    original_transaction_id VARCHAR(255),
    signed_payload TEXT,
    decoded_payload JSONB,
    processed BOOLEAN DEFAULT false,
    processed_at TIMESTAMP WITH TIME ZONE,
    processing_error TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE payment_accounts (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    account_name VARCHAR(100) NOT NULL UNIQUE,
    description TEXT,
    account_number VARCHAR(50),
    bank_name VARCHAR(100),
    bank_code VARCHAR(20),
    account_holder_name VARCHAR(255),
    paystack_subaccount_code VARCHAR(100), -- Paystack subaccount code (e.g., ACCT_xxxxx)
    paystack_subaccount_id VARCHAR(100), -- Paystack subaccount ID
    is_active BOOLEAN DEFAULT true,
    metadata JSONB,
    created_by UUID REFERENCES accounts(id),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE payment_account_split_rules (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    payment_type_id UUID NOT NULL REFERENCES payment_types(id) ON DELETE CASCADE,
    payment_account_id UUID NOT NULL REFERENCES payment_accounts(id) ON DELETE CASCADE,
    split_percentage DECIMAL(5,2) NOT NULL CHECK (split_percentage >= 0 AND split_percentage <= 100),
    is_primary BOOLEAN DEFAULT false,
    priority INTEGER DEFAULT 0, -- Order of application
    is_active BOOLEAN DEFAULT true,
    paystack_split_code VARCHAR(100), -- Paystack split configuration code (e.g., SPL_xxxxx)
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (payment_type_id, payment_account_id)
);

CREATE TABLE payment_account_allocations (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    payment_id UUID NOT NULL REFERENCES payments(id) ON DELETE CASCADE,
    payment_account_id UUID NOT NULL REFERENCES payment_accounts(id) ON DELETE RESTRICT,
    allocation_amount DECIMAL(10,2) NOT NULL CHECK (allocation_amount >= 0),
    allocation_percentage DECIMAL(5,2) NOT NULL CHECK (allocation_percentage >= 0 AND allocation_percentage <= 100),
    is_primary BOOLEAN DEFAULT false,
    notes TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT unique_payment_account UNIQUE (payment_id, payment_account_id)
);

-- A golfer's TYB wallet: pre-funded via Paystack (payment_type 'wallet_topup',
-- no split rule needed — it's a customer deposit, not revenue yet), spent at
-- checkout by creating a normal tee_time/green_fee payment (method='wallet')
-- so the existing split-rule engine allocates it exactly like a Paystack
-- payment would — revenue is recognised at spend time, not top-up time.
CREATE TABLE wallets (
    account_id UUID PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,
    balance DECIMAL(10,2) NOT NULL DEFAULT 0 CHECK (balance >= 0),
    currency VARCHAR(3) NOT NULL DEFAULT 'NGN',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Ledger, not just a mutable balance column — every top-up/debit/refund is a
-- row, so the wallet balance is always reconstructable and auditable.
CREATE TABLE wallet_transactions (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    type VARCHAR(20) NOT NULL CHECK (type IN ('topup', 'debit', 'refund')),
    amount DECIMAL(10,2) NOT NULL CHECK (amount > 0),
    balance_after DECIMAL(10,2) NOT NULL,
    payment_id UUID REFERENCES payments(id) ON DELETE SET NULL,
    notes TEXT,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE holes (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    name VARCHAR(255), -- e.g., "Hole 1", "Hole 2", etc.
    hole_number INTEGER NOT NULL UNIQUE,
    par INTEGER NOT NULL,
    stroke_index INTEGER, 
    description TEXT,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE tee_boxes (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    name VARCHAR(255) NOT NULL UNIQUE, -- e.g., "Championship", "Men's", "Women's", "Senior"
    color VARCHAR(20), -- e.g., "Black", "Blue", "White", "Red"
    meters_total INTEGER DEFAULT 0,
    is_default BOOLEAN DEFAULT false,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE tee_box_holes (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    tee_box_id UUID NOT NULL REFERENCES tee_boxes(id) ON DELETE CASCADE,
    hole_id UUID NOT NULL REFERENCES holes(id) ON DELETE CASCADE,
    meters INTEGER NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(tee_box_id, hole_id)
);

CREATE TABLE scorecards (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    name VARCHAR(255) NOT NULL UNIQUE,
    description TEXT,
    hole_type VARCHAR(20) DEFAULT 'full_18', -- 'front_9', 'back_9', 'full_18'
    hole_count INTEGER NOT NULL CHECK (hole_count IN (9, 18)),
    is_default BOOLEAN DEFAULT false,
    is_active BOOLEAN DEFAULT true,
    created_by UUID REFERENCES accounts(id) ON DELETE SET NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_scorecard_hole_type CHECK (hole_type IN ('front_9', 'back_9', 'full_18'))
);

CREATE TABLE scorecard_holes (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    scorecard_id UUID NOT NULL REFERENCES scorecards(id) ON DELETE CASCADE,
    hole_id UUID NOT NULL REFERENCES holes(id) ON DELETE RESTRICT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(scorecard_id, hole_id)
);

CREATE TABLE scorecard_hole_tee_boxes (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    scorecard_hole_id UUID NOT NULL REFERENCES scorecard_holes(id) ON DELETE CASCADE,
    tee_box_id UUID NOT NULL REFERENCES tee_boxes(id) ON DELETE CASCADE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(scorecard_hole_id, tee_box_id)
);

CREATE TABLE practice_sessions (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    session_date DATE NOT NULL,
    practice_type VARCHAR(50), -- 'driving_range', 'putting_green', 'short_game', 'full_round'
    duration_minutes INTEGER,
    notes TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE reviews (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    account_id UUID NOT NULL UNIQUE REFERENCES accounts(id) ON DELETE CASCADE,
    rating INTEGER NOT NULL CHECK (rating >= 1 AND rating <= 5),
    review_text TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE game_formats (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    name VARCHAR(100) NOT NULL,
    description TEXT,
    format_type VARCHAR(16) NOT NULL, -- 'individual', 'pair', 'team'
    max_players INTEGER,
    scoring_type VARCHAR(30), -- 'stroke', 'stableford', 'match'
    handicapping BOOLEAN DEFAULT false,
    rules JSONB,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT game_formats_name_unique UNIQUE (name),
    CONSTRAINT game_formats_format_type_check CHECK (format_type IN ('individual','pair','team'))
);

CREATE TABLE rounds (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    name VARCHAR(255),
    type VARCHAR(20) DEFAULT 'regular', -- 'regular', 'tournament', 'practice', 'casual'
    game_format_id UUID NOT NULL REFERENCES game_formats(id) ON DELETE RESTRICT,
    scorecard_id UUID NOT NULL REFERENCES scorecards(id) ON DELETE RESTRICT,
    code VARCHAR(10) UNIQUE,
    hole_type VARCHAR(20) DEFAULT 'full_18', -- 'front_9', 'back_9', 'full_18'
    hole_count INTEGER NOT NULL CHECK (hole_count IN (9, 18)),
    starting_hole INTEGER DEFAULT 1, 
    start_date DATE NOT NULL DEFAULT CURRENT_DATE,
    start_time TIME,
    end_date DATE,
    notes TEXT,
    is_complete BOOLEAN DEFAULT false,
    skip_invitations BOOLEAN DEFAULT false,
    settings JSONB DEFAULT '{}'::jsonb,
    -- The confirmed tee-time booking a player-created round is played on.
    -- NULL for tournament/staff-created rounds and rounds that predate the
    -- booking requirement.
    tee_time_booking_id UUID,
    created_by UUID REFERENCES accounts(id) ON DELETE SET NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_type CHECK (type IN ('regular', 'tournament', 'practice', 'casual')),
    CONSTRAINT chk_hole_type CHECK (hole_type IN ('front_9', 'back_9', 'full_18')),
    CONSTRAINT chk_starting_hole CHECK (starting_hole >= 1 AND starting_hole <= 18)
);

CREATE TABLE round_participants (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    round_id UUID NOT NULL REFERENCES rounds(id) ON DELETE CASCADE,
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    tee_box_id UUID REFERENCES tee_boxes(id),
    starting_hole INTEGER DEFAULT 1,
    status VARCHAR(20) DEFAULT 'active', -- 'active', 'invited', 'declined', 'completed', 'withdrawn'
    is_guest BOOLEAN DEFAULT false,
    green_fee_amount DECIMAL(8,2),
    payment_id UUID REFERENCES payments(id),
    qr_code TEXT,
    starter_validated_at TIMESTAMP WITH TIME ZONE,
    starter_validated_by UUID REFERENCES accounts(id) ON DELETE SET NULL,
    starter_validated_hole INTEGER,
    starter_validation_notes TEXT,
    joined_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(round_id, account_id),
    CONSTRAINT chk_participant_status CHECK (status IN ('active', 'invited', 'declined', 'completed', 'withdrawn')),
    CONSTRAINT chk_participant_starter_validated_hole CHECK (
        starter_validated_hole IS NULL OR (starter_validated_hole >= 1 AND starter_validated_hole <= 18)
    )
);

CREATE TABLE round_scores (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    round_id UUID NOT NULL REFERENCES rounds(id) ON DELETE CASCADE,
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    entered_by UUID REFERENCES accounts(id) ON DELETE SET NULL,
    tee_box_id UUID REFERENCES tee_boxes(id),
    hole_number INTEGER NOT NULL, 
    strokes INTEGER NOT NULL CHECK (strokes > 0),
    score_version INTEGER NOT NULL DEFAULT 1,
    notes TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(round_id, account_id, hole_number)
);

CREATE TABLE round_score_events (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    round_id UUID NOT NULL REFERENCES rounds(id) ON DELETE CASCADE,
    actor_account_id UUID REFERENCES accounts(id) ON DELETE SET NULL,
    event_type VARCHAR(30) NOT NULL DEFAULT 'score_update',
    sequence BIGSERIAL NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE round_score_audit_logs (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    round_id UUID NOT NULL REFERENCES rounds(id) ON DELETE CASCADE,
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    hole_number INTEGER NOT NULL,
    actor_account_id UUID REFERENCES accounts(id) ON DELETE SET NULL,
    old_strokes INTEGER,
    new_strokes INTEGER NOT NULL,
    old_version INTEGER,
    new_version INTEGER NOT NULL,
    reason TEXT,
    metadata JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE account_connections (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    friend_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    status VARCHAR(20) DEFAULT 'pending', -- 'pending', 'accepted', 'blocked'
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(account_id, friend_id),
    CHECK (account_id != friend_id)
);

CREATE TABLE account_statistics (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    total_rounds INTEGER DEFAULT 0,
    average_score DECIMAL(5,2),
    best_score INTEGER,
    worst_score INTEGER,
    total_condors INTEGER DEFAULT 0,
    total_albatrosses INTEGER DEFAULT 0,
    total_eagles INTEGER DEFAULT 0,
    total_birdies INTEGER DEFAULT 0,
    total_pars INTEGER DEFAULT 0,
    total_bogeys INTEGER DEFAULT 0,
    total_double_bogeys INTEGER DEFAULT 0,
    total_triple_bogeys INTEGER DEFAULT 0,
    last_updated TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(account_id)
);

CREATE TABLE achievements (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    key VARCHAR(50) NOT NULL UNIQUE,
    name VARCHAR(100) NOT NULL,
    description TEXT,
    icon_name VARCHAR(50),
    category VARCHAR(30) DEFAULT 'general',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE account_achievements (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    achievement_id UUID NOT NULL REFERENCES achievements(id) ON DELETE CASCADE,
    round_id UUID REFERENCES rounds(id) ON DELETE SET NULL,
    earned_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    -- Unguessable public code for the shareable/verifiable achievement link
    -- (GET /api/v1/public/achievements/{code}/, web page /a/{code}).
    share_code VARCHAR(16),
    UNIQUE(account_id, achievement_id)
);

CREATE UNIQUE INDEX account_achievements_share_code_key ON account_achievements(share_code);

CREATE TABLE leaderboards (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    name VARCHAR(255) NOT NULL,
    description TEXT,
    type VARCHAR(50) DEFAULT 'global', -- 'global', 'tournament',
    type_id UUID,
    start_date DATE,
    end_date DATE,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE leaderboard_entries (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    leaderboard_id UUID NOT NULL REFERENCES leaderboards(id) ON DELETE CASCADE,
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    score INTEGER NOT NULL,
    position INTEGER,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(leaderboard_id, account_id)
);

-- Tournament tables
CREATE TABLE tournaments (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    name VARCHAR(255) NOT NULL,
    description TEXT,
    tournament_code VARCHAR(50) UNIQUE NOT NULL,
    tournament_type VARCHAR(50) DEFAULT 'stroke_play', -- 'stroke_play', 'match_play' 
    format VARCHAR(50) DEFAULT 'team', -- 'individual', 'pair', 'team'
    status VARCHAR(50) DEFAULT 'draft', -- 'draft', 'open_registration', 'registration_closed', 'in_progress', 'completed', 'cancelled'
    venue_name VARCHAR(255),
    course_name VARCHAR(255),
    course_id UUID REFERENCES clubs(id) ON DELETE SET NULL,
    registration_start_date TIMESTAMP WITH TIME ZONE,
    registration_end_date TIMESTAMP WITH TIME ZONE,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    max_participants INTEGER,
    min_participants INTEGER DEFAULT 2,
    max_teams INTEGER,
    team_size INTEGER,
    entry_fee DECIMAL(10,2) DEFAULT 0.00,
    -- Separate member / non-member entry fees; NULL falls back to entry_fee.
    entry_fee_member DECIMAL(10,2),
    entry_fee_non_member DECIMAL(10,2),
    currency VARCHAR(3) DEFAULT 'NGN',
    purse_amount DECIMAL(12,2) DEFAULT 0.00,
    handicap_required BOOLEAN DEFAULT false,
    min_handicap DECIMAL(4,1),
    max_handicap DECIMAL(4,1),
    handicap_allowance DECIMAL(5,2) DEFAULT 100.00,
    holes_per_round INTEGER DEFAULT 18,
    scoring_type VARCHAR(50) DEFAULT 'stroke',
    scoring_mode VARCHAR(20) DEFAULT 'gross', -- 'gross', 'net'
    tee_time_mode VARCHAR(20) DEFAULT 'tee_times', -- 'tee_times', 'shotgun'
    cut_enabled BOOLEAN DEFAULT false,
    cut_after_round INTEGER,
    cut_top_n INTEGER,
    divisions JSONB, -- [{name, min_handicap, max_handicap, age_range, gender, eligibility}, ...]
    flights JSONB, -- [{name, rules, tee_box_id}, ...]
    prizes JSONB, -- [{"position": 1, "amount": 1000, "description": "First Place"}, ...]
    sponsorships JSONB, -- [{name, tier, value, contact}, ...]
    payout_rules JSONB, -- {type, distribution, ties}
    rules TEXT,
    terms_and_conditions TEXT,
    playoff_rules TEXT,
    registration_requires_approval BOOLEAN DEFAULT true,
    participation_type VARCHAR(30) NOT NULL DEFAULT 'all', -- 'all', 'members_only', 'non_members_only'
    number_of_rounds INTEGER DEFAULT 1,
    scoring_opens_at TIMESTAMP WITH TIME ZONE,
    published_at TIMESTAMP WITH TIME ZONE,
    created_by UUID REFERENCES accounts(id) ON DELETE SET NULL,
    is_active BOOLEAN DEFAULT true,
    is_public BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT tournaments_dates_check CHECK (end_date >= start_date),
    CONSTRAINT tournaments_registration_dates_check CHECK (
        registration_end_date IS NULL OR registration_start_date IS NULL OR 
        registration_end_date >= registration_start_date
    ),
    CONSTRAINT tournaments_participants_check CHECK (max_participants IS NULL OR max_participants >= min_participants),
    CONSTRAINT tournaments_participation_type_check CHECK (participation_type IN ('all', 'members_only', 'non_members_only'))
);

CREATE TABLE tournament_registrations (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    tournament_id UUID NOT NULL REFERENCES tournaments(id) ON DELETE CASCADE,
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    registration_number VARCHAR(50) UNIQUE NOT NULL,
    status VARCHAR(50) DEFAULT 'pending', -- 'pending', 'confirmed', 'waitlisted' 
    registration_role VARCHAR(30) DEFAULT 'player', -- 'player', 'marshal', 'official', 'spectator'
    source VARCHAR(20) DEFAULT 'self', -- 'self', 'admin'
    registered_by_admin BOOLEAN DEFAULT false,
    handicap_at_registration DECIMAL(4,1), -- Snapshot of handicap at registration time
    playing_handicap NUMERIC(6,2), -- handicap_at_registration x tournament handicap_allowance, frozen at registration
    payment_id UUID REFERENCES payments(id),
    payment_status VARCHAR(20) DEFAULT 'pending', -- 'pending', 'paid', 'refunded', 'not_required'
    registration_metadata JSONB,
    registered_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    confirmed_at TIMESTAMP WITH TIME ZONE,
    approved_by UUID REFERENCES accounts(id) ON DELETE SET NULL,
    approval_note TEXT,
    cancelled_at TIMESTAMP WITH TIME ZONE,
    cancellation_reason TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(tournament_id, account_id)
);

CREATE TABLE tournament_registration_roles (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    registration_id UUID NOT NULL REFERENCES tournament_registrations(id) ON DELETE CASCADE,
    tournament_id UUID NOT NULL REFERENCES tournaments(id) ON DELETE CASCADE,
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    role VARCHAR(30) NOT NULL, -- 'player', 'marshal', 'official', 'spectator'
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT tournament_registration_roles_role_check CHECK (role IN ('player', 'marshal', 'official', 'spectator')),
    UNIQUE(registration_id, role)
);


CREATE TABLE tournament_teams (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    tournament_id UUID NOT NULL REFERENCES tournaments(id) ON DELETE CASCADE,
    team_name VARCHAR(255),
    status VARCHAR(50) DEFAULT 'active', -- 'active', 'disbanded'
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(tournament_id, team_name)
);

CREATE TABLE tournament_team_members (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    team_id UUID NOT NULL REFERENCES tournament_teams(id) ON DELETE CASCADE,
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    role VARCHAR(50) DEFAULT 'member', -- 'captain', 'member'
    joined_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(team_id, account_id)
);

CREATE TABLE tournament_scorer_permissions (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    tournament_id UUID NOT NULL REFERENCES tournaments(id) ON DELETE CASCADE,
    registration_id UUID NOT NULL REFERENCES tournament_registrations(id) ON DELETE CASCADE,
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    scope_type VARCHAR(20) NOT NULL, -- 'tournament', 'team', 'player'
    team_id UUID REFERENCES tournament_teams(id) ON DELETE CASCADE,
    player_account_id UUID REFERENCES accounts(id) ON DELETE CASCADE,
    status VARCHAR(20) DEFAULT 'requested', -- 'requested', 'approved', 'revoked'
    is_active BOOLEAN DEFAULT true,
    approved_by UUID REFERENCES accounts(id) ON DELETE SET NULL,
    approved_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT scorer_scope_type_check CHECK (scope_type IN ('tournament', 'team', 'player')),
    CONSTRAINT scorer_status_check CHECK (status IN ('requested', 'approved', 'revoked')),
    CONSTRAINT scorer_scope_target_check CHECK (
        (scope_type = 'tournament' AND team_id IS NULL AND player_account_id IS NULL) OR
        (scope_type = 'team' AND team_id IS NOT NULL AND player_account_id IS NULL) OR
        (scope_type = 'player' AND team_id IS NULL AND player_account_id IS NOT NULL)
    )
);

CREATE TABLE tournament_scorer_permission_holes (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    permission_id UUID NOT NULL REFERENCES tournament_scorer_permissions(id) ON DELETE CASCADE,
    hole_number SMALLINT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT scorer_permission_hole_range_check CHECK (hole_number BETWEEN 1 AND 18),
    UNIQUE(permission_id, hole_number)
);

CREATE TABLE tournament_score_events (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    tournament_id UUID NOT NULL REFERENCES tournaments(id) ON DELETE CASCADE,
    round_id UUID NOT NULL REFERENCES rounds(id) ON DELETE CASCADE,
    actor_account_id UUID REFERENCES accounts(id) ON DELETE SET NULL,
    event_type VARCHAR(30) NOT NULL DEFAULT 'score_update',
    sequence BIGSERIAL NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE tournament_score_audit_logs (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    tournament_id UUID NOT NULL REFERENCES tournaments(id) ON DELETE CASCADE,
    round_id UUID NOT NULL REFERENCES rounds(id) ON DELETE CASCADE,
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    hole_number INTEGER NOT NULL,
    actor_account_id UUID REFERENCES accounts(id) ON DELETE SET NULL,
    old_strokes INTEGER,
    new_strokes INTEGER NOT NULL,
    old_version INTEGER,
    new_version INTEGER NOT NULL,
    reason TEXT,
    metadata JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE tournament_rounds (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    tournament_id UUID NOT NULL REFERENCES tournaments(id) ON DELETE CASCADE,
    round_id UUID NOT NULL REFERENCES rounds(id) ON DELETE CASCADE,
    round_number INTEGER NOT NULL,
    round_date DATE NOT NULL,
    tee_time_start TIME,
    is_final_round BOOLEAN DEFAULT false,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(tournament_id, round_number),
    UNIQUE(round_id),
    CONSTRAINT tournament_rounds_round_number_check CHECK (round_number > 0)
);

CREATE TABLE tournament_results (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    tournament_id UUID NOT NULL REFERENCES tournaments(id) ON DELETE CASCADE,
    team_id UUID REFERENCES tournament_teams(id), -- For team tournaments
    total_score INTEGER NOT NULL,
    total_score_relative_to_par INTEGER, -- e.g., -5, +3, etc.
    rounds_played INTEGER DEFAULT 0,
    position INTEGER,
    status VARCHAR(50) DEFAULT 'completed', -- 'completed', 'withdrawn', 'disqualified'
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE equipment (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    type VARCHAR(50) NOT NULL, -- 'driver', 'iron', 'wedge', 'putter', 'ball', etc.
    brand VARCHAR(100),
    model VARCHAR(100),
    specifications JSONB, -- Store detailed specs as JSON
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE media (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    file_name VARCHAR(255) NOT NULL,
    file_url VARCHAR(500) NOT NULL,
    thumbnail_url VARCHAR(500),
    alt_text VARCHAR(255),
    caption TEXT, 
    media_type VARCHAR(50) DEFAULT 'photo', -- 'photo', 'video', 'audio', 'document'
    file_size_bytes BIGINT,
    file_format VARCHAR(10), -- 'jpg', 'png', 'webp', 'mp4', 'mov', 'mp3', 'wav'
    mime_type VARCHAR(100), -- MIME type of the file
    storage_provider VARCHAR(50) DEFAULT 'minio', -- 'local', 'aws_s3', 'cloudinary', 
    checksum VARCHAR(64), -- File checksum for integrity
    is_active BOOLEAN DEFAULT true,
    uploaded_by UUID REFERENCES accounts(id),
    uploaded_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE gallery (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    media_id UUID NOT NULL REFERENCES media(id) ON DELETE CASCADE,
    category VARCHAR(50) DEFAULT 'general', -- 'general', 'hole_view', 'facility', 
    tags JSONB, -- e.g., ["sunny", "tournament", "drone"]
    is_primary BOOLEAN DEFAULT false, -- Primary image for course
    is_featured BOOLEAN DEFAULT false, -- Featured in course highlights
    priority INTEGER DEFAULT 0, 
    is_public BOOLEAN DEFAULT true,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE account_gallery (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    media_id UUID NOT NULL REFERENCES media(id) ON DELETE CASCADE,
    album_name VARCHAR(100),
    is_public BOOLEAN DEFAULT false,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE tee_times (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    tee_date DATE NOT NULL,
    tee_time TIME NOT NULL,
    name VARCHAR(255),
    category VARCHAR(50) NOT NULL DEFAULT 'regular',
    duration_minutes INTEGER DEFAULT 15, -- Time slot duration
    time_slot VARCHAR(20) NOT NULL, -- 'morning', 'afternoon', 'evening'
    max_players INTEGER DEFAULT 4,
    current_players INTEGER DEFAULT 0,
    member_base_price DECIMAL(8,2) NOT NULL,
    non_member_base_price DECIMAL(8,2) NOT NULL,
    discount_percentage DECIMAL(5,2) DEFAULT 0.00, -- e.g., for off-peak times
    final_price DECIMAL(8,2), -- Calculated price after discounts
    is_available BOOLEAN DEFAULT true,
    is_cancelled BOOLEAN DEFAULT false,
    is_system_generated BOOLEAN DEFAULT false,
    is_manual_override BOOLEAN DEFAULT false,
    women_only BOOLEAN NOT NULL DEFAULT false, -- women-only slot (e.g. Thursday Ladies' morning)
    band_label VARCHAR(60), -- label of the settings price band that priced this slot
    cancellation_reason TEXT,
    notes TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT tee_times_date_time_unique UNIQUE (tee_date, tee_time),
    CONSTRAINT tee_times_current_players_non_negative CHECK (current_players >= 0),
    CONSTRAINT tee_times_current_players_not_exceed_max CHECK (current_players <= max_players)
);

CREATE TABLE tee_time_bookings (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    tee_time_id UUID NOT NULL REFERENCES tee_times(id) ON DELETE CASCADE,
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    booking_reference VARCHAR(20) UNIQUE NOT NULL, -- Human-readable booking ID
    booking_date TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    players_count INTEGER NOT NULL CHECK (players_count >= 1 AND players_count <= 4),
    total_price DECIMAL(8,2) NOT NULL,
    price_per_player DECIMAL(8,2),
    booking_status VARCHAR(20) DEFAULT 'pending', -- 'pending', 'status', 'cancelled'
    payment_id UUID REFERENCES payments(id),
    payment_expires_at TIMESTAMP WITH TIME ZONE, -- When payment expires if not completed
    special_requests TEXT,
    starter_checked_in_at TIMESTAMP WITH TIME ZONE,
    starter_checked_in_by UUID REFERENCES accounts(id) ON DELETE SET NULL,
    starter_check_in_notes TEXT,
    cancellation_reason TEXT,
    cancelled_at TIMESTAMP WITH TIME ZONE,
    refund_amount DECIMAL(8,2),
    refunded_at TIMESTAMP WITH TIME ZONE,
    cancelled_by UUID REFERENCES accounts(id) ON DELETE SET NULL,
    -- What cancelled it ('payment_expiry', 'golfer', 'staff', 'closure') and
    -- the status it was cancelled from: a late payment only reinstates or
    -- refunds a booking the expiry cleanup cancelled while still pending.
    cancellation_source VARCHAR(30),
    cancelled_from_status VARCHAR(20),
    -- Per-seat pricing snapshot at booking time (member / non-member / override seats).
    price_breakdown JSONB,
    qr_code TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Named/identified players attached to a tee-time booking. Purely
-- identification metadata alongside tee_time_bookings.players_count (which
-- stays authoritative for capacity/pricing) — lets whoever paid tag who's
-- actually coming, so the starter can identify guests who aren't the payer.
CREATE TABLE tee_time_booking_players (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    booking_id UUID NOT NULL REFERENCES tee_time_bookings(id) ON DELETE CASCADE,
    account_id UUID REFERENCES accounts(id) ON DELETE SET NULL, -- set when matched to an existing member
    is_primary BOOLEAN NOT NULL DEFAULT FALSE, -- the booker themself
    guest_name VARCHAR(200),
    guest_email VARCHAR(255),
    position INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_tee_time_booking_players_booking_id ON tee_time_booking_players(booking_id);
CREATE INDEX idx_tee_time_booking_players_account_id ON tee_time_booking_players(account_id);

CREATE TABLE membership_plans (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    membership_type VARCHAR(50) NOT NULL, -- 'annual', 'monthly', 'family', 'corporate'
    plan_name VARCHAR(100) NOT NULL, -- 'Pebble Beach Annual', 'Local Course Family Plan'
    duration_months INTEGER NOT NULL, 
    description TEXT,
    base_price DECIMAL(10,2) NOT NULL,
    recurring_fee DECIMAL(10,2), -- Fee for auto-renewal (if NULL, uses base_price)
    discount_percentage DECIMAL(5,2) DEFAULT 0.00,
    final_price DECIMAL(10,2),
    benefits JSONB, -- {"unlimited_play": true, "guest_passes": 4, "cart_discount": 0.20}
    restrictions JSONB, -- {"blackout_dates": ["2024-12-25"], "time_restrictions": "weekdays_only"}
    paystack_plan_code VARCHAR(100), -- Paystack plan code for recurring subscriptions
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE account_memberships (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    membership_plan_id UUID NOT NULL REFERENCES membership_plans(id) ON DELETE CASCADE,
    membership_number VARCHAR(20) NOT NULL, -- Human-readable membership ID
    status VARCHAR(20), -- 'active', 'suspended', 'cancelled', 'expired', 'paid', 'new'
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    renewal_date DATE,
    auto_renewal BOOLEAN DEFAULT false,
    form_url TEXT,
    payment_id UUID REFERENCES payments(id),
    paystack_subscription_code VARCHAR(100), -- Paystack subscription code for auto-renewal
    apple_original_transaction_id VARCHAR(255),
    apple_product_id VARCHAR(255),
    apple_environment VARCHAR(50),
    apple_expires_at TIMESTAMP WITH TIME ZONE,
    apple_auto_renew_status BOOLEAN,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    -- A family member / colleague's copy of their main member's row (kept in sync by trigger).
    mirrored_from UUID REFERENCES account_memberships(id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX idx_account_memberships_apple_original_txn_unique
    ON account_memberships(apple_original_transaction_id)
    WHERE apple_original_transaction_id IS NOT NULL;

-- One row per (person, plan, period); pending checkouts and cancelled rows
-- don't count, so paying for a year always creates a new row.
CREATE UNIQUE INDEX idx_account_memberships_period_unique
    ON account_memberships(account_id, membership_plan_id, start_date, end_date)
    WHERE LOWER(COALESCE(status, '')) NOT IN ('pending', 'cancelled');

-- Membership numbers the backfill / an account merge changed, for staff review.
CREATE TABLE membership_number_reassignments (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    old_membership_number VARCHAR(20),
    new_membership_number VARCHAR(20) NOT NULL,
    conflicting_account_id UUID REFERENCES accounts(id) ON DELETE SET NULL,
    reason VARCHAR(30) NOT NULL, -- 'duplicate_number', 'missing_number', 'unified_history', 'merge'
    needs_review BOOLEAN NOT NULL DEFAULT false,
    reviewed_at TIMESTAMP WITH TIME ZONE,
    reviewed_by UUID REFERENCES accounts(id) ON DELETE SET NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_membership_number_reassignments_account_id ON membership_number_reassignments(account_id);

-- Table to track the last used numeric value for each TYB ID prefix
CREATE TABLE IF NOT EXISTS tybid_counters (
    prefix CHAR(1) PRIMARY KEY,
    last_value INTEGER NOT NULL DEFAULT 0
);


-- Settings table for application configuration
CREATE TABLE settings (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    entity_type VARCHAR(50) DEFAULT 'system', -- 'system', 'user', 'round', 'club', etc.
    entity_id UUID, -- nullable for system-wide
    category VARCHAR(50) DEFAULT 'general', -- 'general', 'payment', 'notification'
    setting_key VARCHAR(100) NOT NULL, -- e.g., 'system_settings', 'user_settings'
    setting_value JSONB, -- JSON value (string, number, bool, object, array)
    description TEXT,
    is_public BOOLEAN DEFAULT false, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT settings_unique_scope UNIQUE (entity_type, entity_id, setting_key)
);

-- Notifications table for storing user notifications
CREATE TABLE notifications (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    user_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    type VARCHAR(50) NOT NULL, -- 'round_invitation', 'connection_request', 
    title VARCHAR(255) NOT NULL,
    message TEXT NOT NULL,
    data JSONB, 
    is_read BOOLEAN DEFAULT false,
    is_action_required BOOLEAN DEFAULT false,
    action_url VARCHAR(500), -- URL to navigate to when notification is clicked
    expires_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    read_at TIMESTAMP WITH TIME ZONE
);

-- One row per broadcast *send* (not per recipient -- that's `notifications`,
-- which gets one `club_news` row per recipient with no way to group them
-- back into "the campaign that created them"). This is what the admin
-- broadcast history and audience targeting are built on.
CREATE TABLE broadcasts (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    title VARCHAR(255) NOT NULL,
    message TEXT NOT NULL,
    action_url VARCHAR(500),
    account_types JSONB, -- e.g. ["golfer","staff"]; null/empty = every active, non-guest account
    send_push BOOLEAN DEFAULT true,
    send_email BOOLEAN DEFAULT false,
    recipient_count INTEGER NOT NULL DEFAULT 0,
    created_by UUID REFERENCES accounts(id),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- One row per staff email broadcast (manual single sends are not recorded).
CREATE TABLE email_campaigns (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    name VARCHAR(120) NOT NULL,
    subject VARCHAR(150) NOT NULL,
    message JSONB NOT NULL, -- the structured message as sent
    audience JSONB NOT NULL, -- {account_types, plan_ids, membership_status}
    recipient_count INTEGER NOT NULL DEFAULT 0,
    sent_count INTEGER NOT NULL DEFAULT 0,
    failed_count INTEGER NOT NULL DEFAULT 0,
    status VARCHAR(20) NOT NULL DEFAULT 'sending', -- sending, sent, partial, failed
    created_by UUID REFERENCES accounts(id),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    finished_at TIMESTAMP WITH TIME ZONE
);
CREATE INDEX idx_email_campaigns_created_at ON email_campaigns(created_at DESC);

-- The website CMS password: one row, hash only. Set from the admin (Settings, Website CMS);
-- the website's CMS sign-in asks the API. No generic collection route may read this table.
CREATE TABLE website_cms_access (
    id SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    password_hash TEXT NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_by UUID REFERENCES accounts(id) ON DELETE SET NULL
);

-- Admin-editable copy for a notification kind (booking_nudge, club_news...).
-- `variants` is a list of {tone, title, body} with {{placeholder}}s; one is
-- picked per recipient per day so repeated sends don't read the same. A key
-- with no row falls back to the defaults in notification_center/templates.py.
CREATE TABLE notification_templates (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    key VARCHAR(80) NOT NULL UNIQUE,
    category VARCHAR(30) NOT NULL,
    name VARCHAR(120) NOT NULL,
    variants JSONB NOT NULL DEFAULT '[]'::jsonb,
    channels JSONB NOT NULL DEFAULT '{"push": true, "in_app": true, "email": false}'::jsonb,
    is_active BOOLEAN NOT NULL DEFAULT true,
    updated_by UUID REFERENCES accounts(id) ON DELETE SET NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Per-golfer, per-category channel switches (Settings -> Notifications). No
-- row = on. The `account` category is always delivered regardless.
CREATE TABLE notification_preferences (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    category VARCHAR(30) NOT NULL,
    push BOOLEAN NOT NULL DEFAULT true,
    in_app BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT notification_preferences_account_category_unique UNIQUE (account_id, category)
);

-- Daily "book a round" nudge opt-in and preferred local time per golfer.
-- last_nudged_on keeps the worker to one nudge per day.
CREATE TABLE booking_nudge_preferences (
    account_id UUID PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,
    enabled BOOLEAN NOT NULL DEFAULT true,
    nudge_time TIME,
    last_nudged_on DATE,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- "Remind me to book" requests a golfer schedules for themselves.
CREATE TABLE booking_reminders (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    remind_at TIMESTAMP WITH TIME ZONE NOT NULL,
    target_date DATE,
    note VARCHAR(280),
    status VARCHAR(20) NOT NULL DEFAULT 'scheduled',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    sent_at TIMESTAMP WITH TIME ZONE,
    CONSTRAINT booking_reminders_status_check CHECK (status IN ('scheduled', 'sent', 'cancelled'))
);

CREATE INDEX idx_booking_reminders_due ON booking_reminders(status, remind_at);
CREATE INDEX idx_booking_reminders_account ON booking_reminders(account_id);

-- Club news articles. Publishing (optionally) notifies every active golfer
-- once; push_sent_at makes that idempotent.
CREATE TABLE club_news (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    title VARCHAR(200) NOT NULL,
    summary VARCHAR(500),
    body TEXT,
    image_url VARCHAR(1000),
    category VARCHAR(50) NOT NULL DEFAULT 'general',
    is_pinned BOOLEAN NOT NULL DEFAULT false,
    status VARCHAR(20) NOT NULL DEFAULT 'draft',
    published_at TIMESTAMP WITH TIME ZONE,
    created_by UUID REFERENCES accounts(id) ON DELETE SET NULL,
    push_sent_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    -- Rich posts. body_doc is a server-sanitized TipTap/ProseMirror JSON
    -- subset (notification_center/rich_text.py); body keeps a plain-text copy.
    post_type VARCHAR(20) NOT NULL DEFAULT 'announcement',
    body_doc JSONB,
    image_thumb_url VARCHAR(1000),
    gallery JSONB NOT NULL DEFAULT '[]'::jsonb,
    cta JSONB,
    tournament_id UUID REFERENCES tournaments(id) ON DELETE SET NULL,
    valid_until TIMESTAMP WITH TIME ZONE,
    is_urgent BOOLEAN NOT NULL DEFAULT false,
    -- Scheduling: staff schedule -> pending_approval -> admin approves ->
    -- scheduled -> a DB-claimed worker publishes at publish_at.
    publish_at TIMESTAMP WITH TIME ZONE,
    expires_at TIMESTAMP WITH TIME ZONE,
    approved_by UUID REFERENCES accounts(id) ON DELETE SET NULL,
    approved_at TIMESTAMP WITH TIME ZONE,
    updated_by UUID REFERENCES accounts(id) ON DELETE SET NULL,
    -- Event posts
    event_start TIMESTAMP WITH TIME ZONE,
    event_end TIMESTAMP WITH TIME ZONE,
    location VARCHAR(255),
    capacity INTEGER,
    show_attendees BOOLEAN NOT NULL DEFAULT true,
    event_cancelled_at TIMESTAMP WITH TIME ZONE,
    event_cancel_reason VARCHAR(500),
    -- Event-update push debounce: last notice sent, and whether a later
    -- logistics edit is waiting for the window to pass (worker sends it).
    event_update_notified_at TIMESTAMP WITH TIME ZONE,
    event_update_pending BOOLEAN NOT NULL DEFAULT false,
    CONSTRAINT club_news_status_check CHECK (status IN ('draft', 'pending_approval', 'scheduled', 'published')),
    CONSTRAINT club_news_post_type_check CHECK (post_type IN ('announcement', 'event', 'tournament', 'offer', 'course_update')),
    CONSTRAINT club_news_capacity_check CHECK (capacity IS NULL OR capacity > 0)
);

CREATE INDEX idx_club_news_feed ON club_news(status, is_pinned, published_at DESC);
CREATE INDEX idx_club_news_scheduled ON club_news(publish_at) WHERE status = 'scheduled';
CREATE INDEX idx_club_news_events ON club_news(event_start) WHERE post_type = 'event';

-- One row per golfer "going" to an event post (un-RSVP deletes the row).
CREATE TABLE club_news_rsvps (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    news_id UUID NOT NULL REFERENCES club_news(id) ON DELETE CASCADE,
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT club_news_rsvps_news_id_account_id_key UNIQUE (news_id, account_id)
);

-- Event reminder claims: one per (event, golfer, kind, event_start), so each
-- reminder goes out once and a rescheduled event gets fresh reminders.
CREATE TABLE club_news_event_reminders (
    news_id UUID NOT NULL REFERENCES club_news(id) ON DELETE CASCADE,
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    kind VARCHAR(10) NOT NULL,
    event_start TIMESTAMP WITH TIME ZONE NOT NULL,
    sent_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (news_id, account_id, kind, event_start)
);

-- Last club-news push per golfer, claimed atomically: at most one
-- (non-urgent) club-news push per golfer per 4 hours.
CREATE TABLE club_news_push_caps (
    account_id UUID PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,
    last_push_at TIMESTAMP WITH TIME ZONE NOT NULL,
    last_news_id UUID
);

-- Device tokens table for push channels (FCM, Expo, APNS, PushKit/VoIP)
CREATE TABLE device_tokens (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    session_id UUID,
    installation_id VARCHAR(150) NOT NULL,
    push_token TEXT NOT NULL,
    platform VARCHAR(20) NOT NULL, -- 'android', 'ios', 'web'
    provider VARCHAR(30), -- 'fcm', 'expo', 'apns', 'apns_voip'
    token_type VARCHAR(30) NOT NULL DEFAULT 'push', -- 'push', 'voip', 'pushkit', 'callkit'
    app_version VARCHAR(255),
    build_version VARCHAR(255),
    device_name VARCHAR(255),
    device_model VARCHAR(255),
    os_name VARCHAR(255),
    os_version VARCHAR(255),
    manufacturer VARCHAR(100),
    is_physical_device BOOLEAN DEFAULT true,
    metadata JSONB,
    is_active BOOLEAN DEFAULT true,
    last_used_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    last_validated_at TIMESTAMP WITH TIME ZONE,
    invalidated_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(account_id, installation_id, token_type)
);

-- Notification deliveries table for delivery/audit trail by channel
CREATE TABLE notification_deliveries (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    notification_id UUID REFERENCES notifications(id) ON DELETE CASCADE,
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    device_token_id UUID REFERENCES device_tokens(id) ON DELETE SET NULL,
    channel VARCHAR(20) NOT NULL, -- 'in_app', 'push', 'email'
    provider VARCHAR(30), -- 'fcm', 'expo', 'apns', 'smtp'
    status VARCHAR(20) NOT NULL DEFAULT 'pending', -- 'pending', 'sent', 'failed', 'skipped'
    provider_message_id VARCHAR(255),
    error_message TEXT,
    payload JSONB,
    sent_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Sessions table for server-side session tracking
-- Admin console roles (see src/core/access.py for the resource list).
CREATE TABLE roles (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    key VARCHAR(64) NOT NULL UNIQUE,
    name VARCHAR(100) NOT NULL,
    description TEXT,
    is_system BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE role_permissions (
    role_id UUID NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
    resource VARCHAR(64) NOT NULL,
    level VARCHAR(16) NOT NULL CHECK (level IN ('view', 'manage')),
    PRIMARY KEY (role_id, resource)
);

ALTER TABLE accounts ADD COLUMN role_id UUID REFERENCES roles(id) ON DELETE SET NULL;
CREATE INDEX idx_accounts_role_id ON accounts (role_id);

CREATE TABLE sessions (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    refresh_token_hash VARCHAR(128) NOT NULL,
    user_agent TEXT,
    ip_address VARCHAR(64),
    status VARCHAR(20) DEFAULT 'active', -- 'active', 'revoked', 'expired'
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    revoked_at TIMESTAMP WITH TIME ZONE,
    device_id TEXT,
    device_name TEXT,
    app_version VARCHAR(32),
    platform VARCHAR(16)
);

CREATE INDEX idx_sessions_active_device ON sessions (device_id) WHERE status = 'active' AND device_id IS NOT NULL;

ALTER TABLE device_tokens
    ADD CONSTRAINT fk_device_tokens_session_id
    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE SET NULL;

-- Verification tokens table for password reset and email verification (using OTP)
CREATE TABLE verification_tokens (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    account_id UUID REFERENCES accounts(id) ON DELETE CASCADE,
    otp VARCHAR(8), -- invitation/otp code (supports legacy 6-char and newer 8-digit flows)
    -- sha256("<token_type>:<id>:<code>") for codes stored hashed (account
    -- deletion, email change); otp is NULL on those rows.
    otp_hash VARCHAR(128),
    token_type VARCHAR(50) NOT NULL, -- 'password_reset', 'email_verification', 'guest_invitation'
    is_used BOOLEAN DEFAULT false,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    used_at TIMESTAMP WITH TIME ZONE,
    metadata JSONB, -- Store additional data like round_id, green_fee_amount for guest invitations
    attempts INTEGER NOT NULL DEFAULT 0, -- wrong OTP guesses; the token is burned after 5
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(account_id, token_type, otp, created_at)
);

-- One row per "activate with your TYBID" request (also for unknown TYBIDs, so
-- responses look identical and rows double as rate-limit counters).
CREATE TABLE account_activations (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    account_id UUID REFERENCES accounts(id) ON DELETE CASCADE,
    tybid_normalized VARCHAR(40) NOT NULL,
    channel VARCHAR(10), -- 'email' (no SMS provider yet)
    destination VARCHAR(255),
    code_hash VARCHAR(128),
    attempts INTEGER NOT NULL DEFAULT 0,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    verified_at TIMESTAMP WITH TIME ZONE,
    activation_token_hash VARCHAR(128),
    token_expires_at TIMESTAMP WITH TIME ZONE,
    completed_at TIMESTAMP WITH TIME ZONE,
    ip_address VARCHAR(64),
    device_id VARCHAR(128),
    initiated_by UUID REFERENCES accounts(id) ON DELETE SET NULL, -- staff, for desk-assisted activation
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_account_activations_tybid_created ON account_activations(tybid_normalized, created_at DESC);
CREATE INDEX idx_account_activations_ip_created ON account_activations(ip_address, created_at DESC);
CREATE INDEX idx_account_activations_device_created ON account_activations(device_id, created_at DESC);
CREATE UNIQUE INDEX account_activations_token_hash_key ON account_activations(activation_token_hash) WHERE activation_token_hash IS NOT NULL;

-- Every email/phone change made on a member's behalf (desk) or by the member.
CREATE TABLE account_contact_audit (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    field VARCHAR(20) NOT NULL,
    old_value VARCHAR(255),
    new_value VARCHAR(255),
    changed_by UUID REFERENCES accounts(id) ON DELETE SET NULL,
    reason TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_account_contact_audit_field CHECK (field IN ('email', 'phone_number', 'email_verified'))
);
CREATE INDEX idx_account_contact_audit_account_created ON account_contact_audit(account_id, created_at DESC);

-- DB claims for background jobs: every uvicorn worker runs the loops, but a
-- unit of work (one daily sweep, one reminder) is done by whoever inserts its
-- row first.
CREATE TABLE scheduled_job_runs (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    job_name VARCHAR(100) NOT NULL,
    run_date DATE,
    run_key VARCHAR(255),
    claimed_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(job_name, run_date),
    UNIQUE(job_name, run_key)
);

-- Account deletion requests: in-app deletions (source 'app', scheduled at
-- once) and public web-form tickets (source 'web_form', pending until staff
-- verify the requester and process it). Requester details are cleared when
-- the account is anonymised.
CREATE TABLE account_deletion_requests (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    account_id UUID REFERENCES accounts(id) ON DELETE SET NULL,
    source VARCHAR(20) NOT NULL CHECK (source IN ('app', 'web_form')),
    status VARCHAR(20) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'scheduled', 'cancelled', 'rejected', 'completed')),
    requester_name VARCHAR(200),
    requester_email VARCHAR(255),
    requester_phone VARCHAR(50),
    requester_tybid VARCHAR(40),
    reason TEXT,
    ip_address VARCHAR(64),
    was_active BOOLEAN, -- accounts.is_active before deactivation, restored on cancel
    deactivation_changes JSONB, -- what deactivation changed (reminders cleared, auto-renewal off, Paystack subscriptions cancelled) for the undo follow-up list
    staff_note TEXT,
    requested_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    processed_by UUID REFERENCES accounts(id) ON DELETE SET NULL,
    processed_at TIMESTAMP WITH TIME ZONE,
    cancelled_by UUID REFERENCES accounts(id) ON DELETE SET NULL,
    cancelled_at TIMESTAMP WITH TIME ZONE,
    completed_at TIMESTAMP WITH TIME ZONE
);
CREATE INDEX idx_account_deletion_requests_status ON account_deletion_requests(status, requested_at DESC);
CREATE INDEX idx_account_deletion_requests_account ON account_deletion_requests(account_id);
CREATE INDEX idx_account_deletion_requests_ip ON account_deletion_requests(ip_address, requested_at DESC);

-- Staff-editable legal pages (plain text with "#" headings, rendered safely
-- on the public /privacy, /terms and /club-rules pages).
CREATE TABLE legal_documents (
    slug VARCHAR(30) PRIMARY KEY CHECK (slug IN ('privacy', 'terms', 'club_rules')),
    title VARCHAR(200) NOT NULL,
    body TEXT NOT NULL,
    updated_by UUID REFERENCES accounts(id) ON DELETE SET NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- In-app support requests from golfers (complaints, refunds, booking/payment
-- problems), worked by staff in the admin Support inbox. The golfer's first
-- message is kept on the request and as the first support_messages row.
CREATE TABLE support_requests (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    reference VARCHAR(20) UNIQUE NOT NULL, -- e.g. SR-7K3Q9P
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    category VARCHAR(20) NOT NULL CHECK (category IN ('refund', 'booking', 'payment', 'membership', 'app', 'other')),
    subject VARCHAR(120) NOT NULL,
    message TEXT NOT NULL CHECK (char_length(message) <= 4000),
    booking_id UUID REFERENCES tee_time_bookings(id) ON DELETE SET NULL,
    payment_id UUID REFERENCES payments(id) ON DELETE SET NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'in_progress', 'resolved', 'closed')),
    assigned_to UUID REFERENCES accounts(id) ON DELETE SET NULL,
    last_message_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    resolved_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
);
CREATE INDEX idx_support_requests_account ON support_requests(account_id, created_at DESC);
CREATE INDEX idx_support_requests_status ON support_requests(status, last_message_at DESC);

CREATE TABLE support_messages (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    request_id UUID NOT NULL REFERENCES support_requests(id) ON DELETE CASCADE,
    author_account_id UUID REFERENCES accounts(id) ON DELETE SET NULL,
    author_role VARCHAR(10) NOT NULL CHECK (author_role IN ('golfer', 'staff')),
    body TEXT NOT NULL CHECK (char_length(body) <= 4000),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
);
CREATE INDEX idx_support_messages_request ON support_messages(request_id, created_at);

CREATE TABLE membership_sync_requests (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    requester_account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    target_account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    tybid VARCHAR(100) NOT NULL,
    requester_email VARCHAR(255),
    status VARCHAR(20) NOT NULL DEFAULT 'pending', -- 'pending', 'approved', 'rejected'
    review_note TEXT,
    reviewed_by UUID REFERENCES accounts(id) ON DELETE SET NULL,
    reviewed_at TIMESTAMP WITH TIME ZONE,
    merged_account_id UUID REFERENCES accounts(id) ON DELETE SET NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Conversations table for chat conversations
CREATE TABLE conversations (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    name VARCHAR(255), -- For group chats, NULL for direct messages
    description TEXT,
    type VARCHAR(20) NOT NULL DEFAULT 'direct', -- 'direct', 'group', 'round'
    type_id UUID, -- Reference to round_id for round-based chats
    created_by UUID NOT NULL REFERENCES accounts(id),
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Conversation participants table
CREATE TABLE conversation_participants (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    role VARCHAR(20) DEFAULT 'member', -- 'admin', 'member'
    joined_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    last_read_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(conversation_id, user_id)
);

-- Messages table for chat messages
CREATE TABLE messages (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    sender_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    content TEXT NOT NULL,
    message_type VARCHAR(20) DEFAULT 'text', -- 'text', 'image', 'file', 'system'
    metadata JSONB, -- For file info, image dimensions, etc.
    reply_to_id UUID REFERENCES messages(id), -- For message replies
    is_edited BOOLEAN DEFAULT false,
    edited_at TIMESTAMP WITH TIME ZONE,
    is_deleted BOOLEAN DEFAULT false,
    deleted_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Audit logs table for tracking changes
CREATE TABLE audit_logs (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    table_name VARCHAR(100) NOT NULL,
    record_id UUID NOT NULL,
    operation VARCHAR(20) NOT NULL, -- 'INSERT', 'UPDATE', 'DELETE'
    old_data JSONB,
    new_data JSONB,
    changed_by UUID, -- Can be NULL if system update
    changed_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Foreign key indexes for better query performance
CREATE INDEX idx_accounts_username ON accounts(username);
CREATE INDEX idx_accounts_email ON accounts(email);
CREATE INDEX idx_accounts_first_name ON accounts(first_name);
CREATE INDEX idx_accounts_last_name ON accounts(last_name);

-- Rounds indexes
CREATE INDEX idx_rounds_created_by ON rounds(created_by);
CREATE INDEX idx_rounds_start_date ON rounds(start_date);
CREATE INDEX idx_rounds_status ON rounds(type, start_date);

-- Round scores indexes (critical for performance)
CREATE INDEX idx_round_scores_round_id ON round_scores(round_id);
CREATE INDEX idx_round_scores_account_id ON round_scores(account_id);
CREATE INDEX idx_round_scores_round_account ON round_scores(round_id, account_id);
CREATE INDEX idx_round_scores_hole_number ON round_scores(round_id, hole_number);
CREATE INDEX idx_round_score_events_round_sequence
    ON round_score_events(round_id, sequence DESC);
CREATE INDEX idx_round_score_audit_round_created
    ON round_score_audit_logs(round_id, created_at DESC);

-- Notifications indexes (critical for user-specific queries)
CREATE INDEX idx_notifications_user_id ON notifications(user_id);
CREATE INDEX idx_notifications_user_read ON notifications(user_id, is_read);
CREATE INDEX idx_notifications_created_at ON notifications(created_at DESC);

-- Device token indexes
CREATE INDEX idx_device_tokens_account_id ON device_tokens(account_id);
CREATE INDEX idx_device_tokens_session_id ON device_tokens(session_id);
CREATE INDEX idx_membership_sync_requests_status_created_at ON membership_sync_requests(status, created_at DESC);
CREATE UNIQUE INDEX uq_membership_sync_requests_pending_pair ON membership_sync_requests(requester_account_id, target_account_id) WHERE status = 'pending';
CREATE INDEX idx_device_tokens_active ON device_tokens(is_active, platform, token_type);

-- Notification delivery indexes
CREATE INDEX idx_notification_deliveries_notification_id ON notification_deliveries(notification_id);
CREATE INDEX idx_notification_deliveries_account_id ON notification_deliveries(account_id);
CREATE INDEX idx_notification_deliveries_status ON notification_deliveries(status, created_at DESC);

-- Account connections indexes
CREATE INDEX idx_account_connections_account_id ON account_connections(account_id);
CREATE INDEX idx_account_connections_friend_id ON account_connections(friend_id);
CREATE INDEX idx_account_connections_status ON account_connections(account_id, status);

-- Tee time bookings indexes
CREATE INDEX idx_tee_time_bookings_account_id ON tee_time_bookings(account_id);
CREATE INDEX idx_tee_time_bookings_date ON tee_time_bookings(booking_date);
CREATE INDEX idx_tee_time_bookings_status ON tee_time_bookings(booking_status);

-- rounds is declared before tee_time_bookings, so its booking FK is added here.
ALTER TABLE rounds
    ADD CONSTRAINT rounds_tee_time_booking_id_fkey
    FOREIGN KEY (tee_time_booking_id) REFERENCES tee_time_bookings(id) ON DELETE SET NULL;
CREATE INDEX idx_rounds_tee_time_booking_id ON rounds(tee_time_booking_id);
-- At most one open (not completed) round per tee-time booking.
CREATE UNIQUE INDEX idx_rounds_one_open_per_booking ON rounds(tee_time_booking_id)
    WHERE is_complete = false AND tee_time_booking_id IS NOT NULL;

-- Payments indexes
CREATE INDEX idx_payments_status ON payments(status);
CREATE INDEX idx_payments_created_at ON payments(created_at DESC);

-- Wallet indexes
CREATE INDEX idx_wallet_transactions_account_created ON wallet_transactions(account_id, created_at DESC);
-- One wallet credit per top-up payment (webhook + verify may race).
CREATE UNIQUE INDEX wallet_transactions_topup_payment_id_key ON wallet_transactions(payment_id) WHERE type = 'topup';
-- One wallet refund per payment (cancel / closure / late-payment refunds may race).
CREATE UNIQUE INDEX wallet_transactions_refund_payment_id_key ON wallet_transactions(payment_id) WHERE type = 'refund';

-- Tournament registrations indexes
CREATE INDEX idx_tournament_registrations_account_id ON tournament_registrations(account_id);
CREATE INDEX idx_tournament_registrations_tournament_id ON tournament_registrations(tournament_id);
CREATE INDEX idx_tournament_registration_roles_tournament_account
    ON tournament_registration_roles(tournament_id, account_id, role);
CREATE INDEX idx_tournament_registration_roles_registration
    ON tournament_registration_roles(registration_id);
CREATE INDEX idx_tournament_scorer_permissions_tournament_account
    ON tournament_scorer_permissions(tournament_id, account_id);
CREATE INDEX idx_tournament_scorer_permissions_registration
    ON tournament_scorer_permissions(registration_id);
CREATE INDEX idx_tournament_scorer_permissions_status
    ON tournament_scorer_permissions(tournament_id, account_id, status);
CREATE INDEX idx_tournament_scorer_permission_holes_permission
    ON tournament_scorer_permission_holes(permission_id);
CREATE INDEX idx_tournament_score_events_tournament_sequence
    ON tournament_score_events(tournament_id, sequence DESC);
CREATE INDEX idx_tournament_score_events_round
    ON tournament_score_events(round_id, sequence DESC);
CREATE INDEX idx_tournament_score_audit_tournament_round
    ON tournament_score_audit_logs(tournament_id, round_id, created_at DESC);

-- Memberships indexes
CREATE INDEX idx_account_memberships_account_id ON account_memberships(account_id);
CREATE INDEX idx_account_memberships_status ON account_memberships(status);

-- Media and gallery indexes
CREATE INDEX idx_media_uploaded_by ON media(uploaded_by);
CREATE INDEX idx_account_gallery_account_id ON account_gallery(account_id);

-- Messages and conversations indexes
CREATE INDEX idx_messages_conversation_id ON messages(conversation_id);
CREATE INDEX idx_messages_sender_id ON messages(sender_id);
CREATE INDEX idx_messages_created_at ON messages(created_at DESC);
CREATE INDEX idx_conversations_updated_at ON conversations(updated_at DESC);

CREATE INDEX idx_audit_logs_table_record ON audit_logs(table_name, record_id);
CREATE INDEX idx_audit_logs_changed_at ON audit_logs(changed_at DESC);

-- Feature flags: which account last used each phone, and which arm each
-- phone landed in per flag (see migrations/20261023100000.sql).
CREATE TABLE feature_flag_devices (
    bucket_id VARCHAR(64) PRIMARY KEY,
    account_id UUID REFERENCES accounts(id) ON DELETE SET NULL,
    platform VARCHAR(16),
    app_version VARCHAR(32),
    first_seen_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_feature_flag_devices_account ON feature_flag_devices (account_id);

CREATE TABLE feature_flag_assignments (
    flag_key VARCHAR(50) NOT NULL,
    bucket_id VARCHAR(64) NOT NULL REFERENCES feature_flag_devices(bucket_id) ON DELETE CASCADE,
    arm VARCHAR(50) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (flag_key, bucket_id)
);

-- Members correct their own details and add family members / colleagues from
-- the public repository. Nothing applies until staff approve it, so every
-- submission is a row here.
CREATE TABLE member_change_requests (
    id UUID PRIMARY KEY DEFAULT (gen_random_uuid()),
    -- The member the request is about (for 'add_member', the main member; none for 'join').
    account_id UUID REFERENCES accounts(id) ON DELETE CASCADE,
    kind VARCHAR(20) NOT NULL,
    changes JSONB NOT NULL,
    photo_url TEXT,
    contact VARCHAR(255),
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    review_note TEXT,
    reviewed_by UUID REFERENCES accounts(id) ON DELETE SET NULL,
    reviewed_at TIMESTAMP WITH TIME ZONE,
    -- For an approved 'add_member', the account it created.
    created_account_id UUID REFERENCES accounts(id) ON DELETE SET NULL,
    -- Staff let the member edit their repository profile again (this request no longer locks it).
    reopened_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_member_change_requests_kind CHECK (kind IN ('profile', 'add_member', 'join', 'plan')),
    CONSTRAINT chk_member_change_requests_account CHECK (kind = 'join' OR account_id IS NOT NULL),
    CONSTRAINT chk_member_change_requests_status CHECK (status IN ('pending', 'approved', 'rejected'))
);
CREATE INDEX idx_member_change_requests_status ON member_change_requests (status, created_at);
CREATE INDEX idx_member_change_requests_account_id ON member_change_requests (account_id);

CREATE INDEX idx_accounts_primary_account_id ON accounts (primary_account_id) WHERE primary_account_id IS NOT NULL;
CREATE INDEX idx_account_memberships_mirrored_from ON account_memberships (mirrored_from) WHERE mirrored_from IS NOT NULL;
