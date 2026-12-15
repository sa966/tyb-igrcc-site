"""Every feature the app can switch by flag (System Settings -> Feature
flags). The app asks the server about each of these keys; a feature nobody
has configured gets its default. Existing features default on (a flag is a
kill switch: off shows "temporarily unavailable"); new features default off
until they're rolled out. Keep the keys in step with FEATURE_DEFAULTS in the
mobile app's lib/feature-flags.ts.
"""

FEATURE_CATALOG = [
    # Sign-in
    {"key": "new_auth_screens", "section": "Sign-in", "name": "New sign-in screens", "default": False,
     "description": "Redesigned sign-in and sign-up."},
    {"key": "google_sign_in", "section": "Sign-in", "name": "Google sign-in", "default": True,
     "description": "Continue with Google."},
    {"key": "apple_sign_in", "section": "Sign-in", "name": "Apple sign-in", "default": True,
     "description": "Continue with Apple (iPhone)."},
    {"key": "guest_invitation_codes", "section": "Sign-in", "name": "Guest invitation codes", "default": True,
     "description": "Guests join with a code."},
    {"key": "whatsapp_support", "section": "Sign-in", "name": "WhatsApp support button", "default": False,
     "description": "WhatsApp button on sign-in screens."},
    # Home
    {"key": "home_wallet_card", "section": "Home", "name": "Wallet balance", "default": True,
     "description": "Balance and top-up button on home."},
    {"key": "home_quick_actions", "section": "Home", "name": "Quick actions", "default": True,
     "description": "Book, History, Stats, Transactions buttons."},
    {"key": "home_live_scores", "section": "Home", "name": "Live score banner", "default": True,
     "description": "Live tournament score on home."},
    {"key": "home_club_news", "section": "Home", "name": "Club news", "default": True,
     "description": "News on home."},
    {"key": "home_round_invitations", "section": "Home", "name": "Round invitations", "default": True,
     "description": "Invitations to join a round."},
    {"key": "home_upcoming_tee_times", "section": "Home", "name": "Upcoming tee times", "default": True,
     "description": "Your next bookings on home."},
    {"key": "home_recent_rounds", "section": "Home", "name": "Recent rounds", "default": True,
     "description": "Your last rounds on home."},
    {"key": "home_tournaments", "section": "Home", "name": "Tournaments", "default": True,
     "description": "Your tournaments and ones to join."},
    # Booking
    {"key": "tee_time_booking", "section": "Booking", "name": "Tee-time booking", "default": True,
     "description": "Book a tee time."},
    {"key": "guest_invites", "section": "Booking", "name": "Inviting guests", "default": True,
     "description": "Members invite guests."},
    # Payments
    {"key": "online_payments", "section": "Payments", "name": "Online payments", "default": True,
     "description": "Card and bank payments."},
    {"key": "wallet", "section": "Payments", "name": "Wallet", "default": True,
     "description": "Wallet balance and top-ups."},
    # Rounds & scoring
    {"key": "rounds", "section": "Rounds & scoring", "name": "Rounds and live scoring", "default": True,
     "description": "Start and score rounds."},
    {"key": "stats", "section": "Rounds & scoring", "name": "Stats", "default": True,
     "description": "Player stats."},
    # Tournaments
    {"key": "tournaments", "section": "Tournaments", "name": "Tournaments", "default": True,
     "description": "Tournaments and entries."},
    {"key": "tournament_scoreboard", "section": "Tournaments", "name": "Live scoreboards", "default": True,
     "description": "Live scoreboards."},
    # Club
    {"key": "club_news", "section": "Club", "name": "Club news", "default": True,
     "description": "Club news."},
    {"key": "notifications", "section": "Club", "name": "Notifications inbox", "default": True,
     "description": "In-app inbox (push not affected)."},
    {"key": "support_requests", "section": "Club", "name": "Support requests", "default": True,
     "description": "Open and reply to requests."},
    # Profile
    {"key": "profile_editing", "section": "Profile", "name": "Edit profile", "default": True,
     "description": "Edit details and photo."},
    {"key": "achievements", "section": "Profile", "name": "Achievements", "default": True,
     "description": "Badges and celebrations."},
    {"key": "booking_history", "section": "Profile", "name": "Booking history", "default": True,
     "description": "Past and upcoming bookings."},
    {"key": "transactions", "section": "Profile", "name": "Transactions", "default": True,
     "description": "Wallet transaction history."},
    # Membership
    {"key": "membership", "section": "Membership", "name": "Membership", "default": True,
     "description": "Renew, pay and link membership."},
    # Staff
    {"key": "starter_desk", "section": "Staff", "name": "Starter desk", "default": True,
     "description": "Starter check-in and walk-ins."},
    {"key": "marshal_scoring", "section": "Staff", "name": "Marshal scoring", "default": True,
     "description": "Marshal scoring."},
    # Notifications
    {"key": "smart_booking_nudges", "section": "Notifications", "name": "Smart booking reminders", "default": False,
     "description": "Daily reminder uses their usual tee time, filling-up mornings and low wallet."},
    {"key": "pidgin_notifications", "section": "Notifications", "name": "Pidgin reminders", "default": False,
     "description": "Mix Pidgin wording into booking reminders."},
    # App
    {"key": "background_updates", "section": "App", "name": "Background updates", "default": False,
     "description": "Quiet updates, no restart screen."},
    {"key": "ui_revamp", "section": "App", "name": "New app look", "default": False,
     "description": "General Sans and serif headings, pill buttons, softer cards, larger tap areas. Applies the next time the app opens."},
    {"key": "annual_subscription_prompt", "section": "Membership", "name": "Annual subscription prompt", "default": False,
     "description": "Full-screen prompt when the app opens while the annual subscription is open and unpaid."},
]

FEATURES_BY_KEY = {f["key"]: f for f in FEATURE_CATALOG}
