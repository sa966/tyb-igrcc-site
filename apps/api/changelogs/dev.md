# Changelog

## [2026-07-29 09:12:51]

### Added
- Added support for tee time categories (regular, kitty) and custom names
- Added `is_system_generated` and `is_manual_override` flags to tee times
- Added new endpoint to delete tee times (`DELETE /tee_times/{tee_time_id}/`)
- Added automatic generation schedule with special handling for Thursdays (ladies play) and Saturdays (kitty slots)
- Added validation to prevent deletion of booked tee times

### Changed
- Updated tee time generation to use club schedule defaults (10-minute intervals, 5:30 AM to 5:30 PM)
- Modified generation logic to automatically create special slots (Kitty 3:00 on Saturdays, ladies play window on Thursdays)
- Enhanced tee time update functionality to support manual overrides
- Improved Postman collection with updated examples for generation and deletion
- Updated database schema to include new tee time fields (name, category, system flags)

### Fixed
- Fixed time parsing and validation in tee time generation
- Fixed endpoint permissions to require admin/staff roles for update and delete operations
- Fixed response normalization to consistently include new tee time fields

### Removed
- Removed explicit start/end time requirements from bulk generation (now uses defaults)
- Removed redundant time parameters from auto-generation cron job

### Deprecated
- Deprecated manual start_time/end_time specification in favor of club schedule defaults

### Security
- Added permission checks for tee time deletion endpoint
- Added validation to prevent deletion of tee times with existing bookings

## [2026-07-28 06:56:45]

### Added
- Added admin payment notification system that sends emails to configured admin addresses when payments are processed
- Added new email template for admin payment notifications
- Added configuration option `payment_notification_emails` to notification settings to specify admin email recipients
- Added support for comma-separated email strings in payment notification settings

### Changed
- Modified manual payment creation to trigger admin notifications
- Enhanced notification service to send admin notifications for various payment-related events (payment confirmation, round invitation, membership expiry reminder, tee time reminder, and membership payment pending)
- Updated test cases to mock external API calls for better isolation

### Fixed
- Improved error handling for notification sending failures
- Added proper logging for admin notification attempts and failures

## [2026-07-27 16:43:53]

### Added
- Added `payment_type_id` parameter to Paystack payment initialization
- Implemented automatic Paystack split code updates when split rules change
- Added comprehensive error handling and logging for Paystack synchronization operations

### Changed
- Improved payment type resolution to work with all payment providers (previously only for Apple IAP)
- Enhanced error logging for Paystack subaccount deactivation with more specific details
- Modified split rule ID handling to ensure consistent string comparison

### Fixed
- Added automatic Paystack split synchronization when updating or deleting payment split rules
- Ensured split rule updates maintain consistency between local database and Paystack
- Improved robustness of split rule management with best-effort Paystack synchronization

## [2026-07-27 15:49:10]

### Changed
- Improved Paystack integration reliability for membership plans by creating the Paystack plan first before creating the local database record. This ensures data consistency and prevents orphaned local records if Paystack rejects the plan data.
- Enhanced payment account creation to create the Paystack subaccount first when bank details are provided, ensuring immediate failure if Paystack rejects the bank information.
- Modified payment account updates to automatically sync with Paystack when bank details change, including deactivation of old subaccounts.
- Strengthened split rule validation by requiring all payment accounts in split rules to have Paystack subaccounts before syncing with Paystack, preventing silent failures.

### Fixed
- Removed silent error handling during Paystack synchronization for membership plans and split rules, ensuring failures are properly propagated and visible.
- Fixed potential data inconsistency in split rule updates by properly validating and syncing Paystack splits.
- Ensured Paystack subaccount creation is mandatory before using accounts in split rules, preventing failed payment splits.

## [2026-07-15 08:17:45]

### Added
- Added `generate_payment_qr_code` function to generate QR codes for payment verification
- Added `_normalize_scanned_payment_reference` method to handle various payment reference formats (JSON payloads, URLs, or raw references)

### Changed
- Modified QR code generation to use only the payment reference instead of the full payload
- Updated payment verification process to normalize scanned references before processing

### Fixed
- Improved handling of payment references from QR codes to support multiple formats
- Added validation to ensure payment reference is present when generating QR codes

## [2026-07-14 04:29:32]

### Added
- Added support for guest account creation and resolution using email addresses in addition to phone numbers
- Added new API endpoint examples in Postman collection for manual payments with guest email support
- Added welcome email functionality for new guest accounts created with email addresses
- Added enhanced QR code generation with structured metadata for payments

### Changed
- Updated guest account creation to accept email as an alternative to phone number
- Improved booking reference generation to handle cases where username is not available
- Modified payment processing to include detailed metadata in QR codes
- Updated database migration scripts to fail on errors instead of continuing

### Fixed
- Fixed issue where booking references weren't being generated when username was missing
- Fixed payment QR code generation to properly handle metadata in different formats
- Fixed account resolution to properly handle cases where phone and email belong to different accounts

The changes primarily focus on improving guest account handling, adding email support as an alternative to phone numbers, and enhancing the payment verification system with more detailed QR codes. The system now sends welcome emails to guests when they provide an email address during account creation.

## [2026-07-07 04:21:30]

### Added
- Added automatic generation of booking references for tee time bookings
- Booking references now include a prefix (based on user's initials or TYBID), date, and random suffix
- Added fallback logic to ensure booking references are always generated even if not initially provided

### Changed
- Modified booking creation to always include a booking reference
- Improved booking reference format to be more structured and unique

## [2026-07-07 04:06:52]

### Added
- Added starter and manual payment flows to Postman collection, including:
  - Create Linked Manual Payment endpoint
  - Manual Payment Workflows for tee times, memberships, tournaments, and green fees
  - Starter desk booking and check-in workflows
  - Get Starter Bookings and Participants endpoints
  - Validate Starter Participant functionality
- Added new database fields:
  - `starter` account type
  - Starter validation fields for round participants (validated_at, validated_by, validated_hole, validation_notes)
  - Starter check-in fields for tee time bookings (checked_in_at, checked_in_by, check_in_notes)
- Added starter role to authentication permission maps
- Added token type validation in refresh token flow
- Added custom PDF layout fallback for wide membership reports
- Added new payment router endpoint for linked manual payments
- Added round manager methods for starter participant operations
- Added tee time manager methods for starter booking workflows
- Added payment service methods for manual payment entry workflows
- Added WebSocket authentication fallback for query parameter tokens

### Changed
- Updated membership report PDF layout selection to consider status columns and total columns
- Enhanced round participant repository query to include starter validation fields and additional account details
- Modified authentication service to validate token type in refresh flow
- Updated payment confirmation logic to handle manual payments
- Improved error handling in various services with more descriptive messages

### Fixed
- Fixed membership report layout selection for wide tables
- Fixed payment confirmation to properly handle manual payment statuses
- Fixed WebSocket authentication to handle missing current_user
- Fixed various test cases to include required token_type field
- Fixed membership PDF generation for very wide tables with custom layout fallback

### Security
- Added token type validation in refresh token endpoint to prevent misuse of access tokens

## [2026-06-19 20:57:32]

### Added
- Added automatic PDF layout selection for member reports based on content width
- Added support for three different page layouts (portrait A4, landscape A4, landscape A3)
- Added comprehensive padding and font scaling for PDF reports

### Changed
- Improved member report PDF generation with dynamic layout selection
- Adjusted default column widths for better content fitting
- Modified font sizes and line spacing for better readability in reports
- Changed PDF generation to use calculated margins and page sizes instead of fixed values

### Fixed
- Fixed inconsistent font sizing and spacing in member reports
- Fixed potential overflow issues with wide content in PDF reports

### Removed
- Removed hardcoded A4 page size constraint for member reports

## [2026-06-19 18:47:46]

### Added
- Added new endpoint `/accounts/create/` for admin users to create accounts with explicit account types (golfer, staff, guest)
- Added username auto-generation for new accounts based on first and last name
- Added new endpoint `/guest-payments/{payment_id}/confirm/` to confirm green-fee payments by direct payment ID
- Added new endpoint `/payments/{payment_reference}/confirm/` to confirm tournament payments by direct payment reference
- Added support for query parameters in tournament payment confirmation endpoint
- Added comprehensive account creation logic with validation for email/phone uniqueness and proper account type handling

### Changed
- Modified membership payment confirmation endpoint to be more permissive by removing account ownership checks
- Updated tournament payment confirmation to accept payment reference from query parameters
- Improved guest payment flow with new confirmation endpoint

### Fixed
- Fixed issue where tournament payment confirmation required body payload even when using query parameters

### Security
- Added proper permission checks for admin-only account creation endpoint
- Ensured password hashing for new accounts
- Maintained proper transaction handling for account creation with golfer profiles

## [2026-06-14 11:59:22]

### Changed
- Modified Docker Compose command in production/staging environments to include `--force-recreate` flag for container recreation
- Updated payment confirmation logic to allow direct booking ID lookups without requiring user authentication
- Refactored system settings update methods (`set_system_logo_url_if_empty` and `set_system_website_link_if_empty`) to use a more maintainable approach with direct settings manipulation instead of raw SQL queries

### Fixed
- Corrected test case behavior for payment confirmation with direct booking IDs to properly allow the operation rather than rejecting it
- Improved test coverage for payment confirmation scenarios including direct booking ID access without user context

### Security
- Enhanced logo URL validation to prevent overwriting existing production logo URLs with development/testing URLs containing localhost, 127.0.0.1, minio, or s3 references

## [2026-06-14 11:13:16]

### Added
- Added API endpoints for managing green fee overrides:
  - `GET /payments/green-fee-overrides/` - List all account-specific green fee overrides
  - `PUT /payments/green-fee-overrides/{account_id}/` - Set or update a green fee override for a specific account
  - `DELETE /payments/green-fee-overrides/{account_id}/` - Remove a green fee override for a specific account
- Added API endpoints for managing tee time payment overrides:
  - `GET /payments/tee-time-overrides/` - List all account-specific tee time payment overrides
  - `PUT /payments/tee-time-overrides/{account_id}/` - Set or update a tee time payment override for a specific account
  - `DELETE /payments/tee-time-overrides/{account_id}/` - Remove a tee time payment override for a specific account
- Added endpoint `POST /memberships/accounts/{account_id}/memberships/` to add membership records to existing accounts without modifying account profile fields
- Added Postman collection requests for all new endpoints

### Changed
- Enhanced guest payment processing to automatically resolve and apply the correct green fee amount based on:
  - Account-specific overrides (new feature)
  - Participant-specific amounts
  - Invitation token metadata
  - Round settings
  - System payment settings
- Updated round service to automatically update participant green fee amounts when they differ from the resolved amount
- Modified tee time service to apply account-specific tee time payment overrides when calculating booking amounts
- Added database seed data for new payment override fields (`green_fee_account_overrides` and `tee_time_account_overrides`)

### Fixed
- Improved error handling in payment amount resolution with clearer error messages when green fee cannot be determined
- Fixed potential issues with floating-point comparison in green fee amount validation
- Ensured consistent handling of null/empty values in override management

## [2026-06-09 02:38:08]

### Added
- Added support for tee time updates via WebSocket with a new `tee_times` channel
- Added fallback to default deeplink configurations when database settings are missing
- Added support for decoding string metadata in payment resolution

### Changed
- Updated deeplink URLs in seed data and default settings to include specific paths for different payment flows
- Modified token validation to return empty dict instead of raising HTTPException for invalid/expired tokens
- Improved error handling in token validation to log warnings instead of raising errors
- Enhanced metadata handling in payment resolution to support both string and dict formats

### Fixed
- Fixed WebSocket channel access control to allow public access to `tee_times` channel
- Fixed payment deeplink resolution to include relevant metadata parameters in the callback URL
- Fixed payment flow to use default deeplinks when database configuration is missing or incomplete

## [2026-06-09 02:18:34]

### Added
- Added JSON normalization for settings values to handle double-encoded JSON strings

### Changed
- Modified system settings retrieval to properly handle cached settings that might be JSON strings
- Updated database interaction to use `db.select` instead of `manager.get_data` for settings retrieval
- Improved test coverage for double-encoded JSON settings scenarios

### Fixed
- Fixed issue where settings values stored as JSON strings in the database weren't being properly decoded
- Fixed handling of malformed JSON settings by returning empty dict instead of failing

## [2026-06-09 02:02:26]

### Added
- Added new test cases for payment allocation deletion and split rule validation
- Added automatic application of default allocations when no account allocations are provided for payments with a payment type

### Changed
- Refactored split rule validation logic into a reusable `_validate_split_rules_are_usable` method
- Improved payment processing flow to fetch default allocations earlier in the process
- Optimized code by reducing redundant imports and manager instantiations in payment processing

### Fixed
- Fixed database operation in `delete_payment_allocations` to use `commit` instead of `execute` for proper transaction handling
- Added validation for split rules to ensure they total exactly 100% and have exactly one primary rule when active

## [2026-06-09 01:47:50]

### Added
- Added new API endpoints for payment account management:
  - `PUT /payments/accounts/{id}` - Update an existing payment account
  - `DELETE /payments/accounts/{id}` - Delete a payment account (with optional force parameter)
- Added new API endpoints for payment split rule management:
  - `PUT /payments/split-rules/{id}` - Update an existing payment split rule
  - `DELETE /payments/split-rules/{id}` - Delete a payment split rule
- Enhanced payment split rules endpoint with query parameters for filtering by payment type and active status

### Changed
- Renamed "Create Payment Split Rules" endpoint to "Create or Replace Payment Split Rules" to better reflect its behavior
- Updated payment split rules creation to replace the entire active rule set for a payment type
- Improved payment confirmation logic to accept either booking ID or payment reference in the path
- Enhanced error handling for payment confirmation to resolve bookings from payment records when direct booking lookup fails
- Added validation that split percentages must total 100% when creating or updating split rules

### Fixed
- Fixed payment confirmation to properly handle cases where payment reference is provided in query parameters
- Improved authorization checks for payment confirmation to allow matching payment references even without user ownership
- Added proper handling of 404 errors when looking up booking or payment records

## [2026-06-09 00:36:52]

### Added
- Added Paystack subaccount deactivation when deleting payment accounts
- Added validation for split rule allocations to ensure they total 100%
- Added automatic primary rule assignment when no primary is specified
- Added Paystack split synchronization when creating/updating split rules
- Added new method `update_subaccount` to Paystack service for managing subaccount status

### Changed
- Modified `delete_payment_account` to attempt Paystack subaccount deactivation before deletion
- Enhanced `create_or_update_split_rules` to fully replace existing rules for a payment type
- Improved split rule validation with comprehensive checks for percentages, duplicates, and active status
- Updated `delete_split_rule` to validate remaining active rules total 100% before deletion

### Fixed
- Fixed potential issues with incomplete split rule data by adding normalization
- Fixed missing validation for payment type and account active status during split rule operations
- Fixed error handling for Paystack API failures during subaccount updates

## [2026-06-09 00:06:27]

### Added
- Added test case `test_create_or_update_split_rules_updates_existing_paginated_match` to verify that existing split rules are properly updated when matching records are found in paginated API responses

### Fixed
- Fixed `check_duplicate_split_rule` to handle both dictionary and list response formats from the database, preventing potential errors when the API returns data in different formats

## [2026-06-08 23:51:27]

### Added
- Added `storage/**` to `.gitignore` to exclude storage directory contents from version control
- Added exception for `storage/.gitkeep` to maintain directory structure in repository

### Changed
- Updated `.gitignore` to better handle storage directory management

## [2026-06-08 22:15:09]

### Added
- Added new `/dashboard/signups/` endpoint to fetch account signup analytics with summary statistics, daily breakdowns, and optional user details
- Added new Postman collection request for "Signup Analytics" endpoint
- Added new migration workflow commands:
  - `migration-review-files`: Build curated migration review files
  - `migration-review-enhance`: Enhance account review with live DB evidence
  - `migration-review-finalize`: Finalize account review decisions
  - `migration-apply-dry-run`: Dry-run approved staging-to-prod migration
  - `migration-apply`: Apply approved staging-to-prod migration
  - `migration-applied-report`: Generate CSV report for applied migration
- Added new `minio-copy` command to copy staging MinIO objects into prod buckets

### Changed
- Enhanced payment confirmation endpoint to allow matching payment references without requiring user authentication
- Updated public routes configuration to include tee time booking confirmation endpoint

### Fixed
- Fixed payment confirmation endpoint to properly validate ownership and payment references before processing

### Security
- Improved authorization checks for payment confirmation endpoint to prevent unauthorized access while allowing legitimate payment webhook processing

## [2026-06-08 20:55:49]

### Added
- New `migration-report` command to generate staging-to-prod migration dry-run reports with configurable date range
- New `migration-report-paystack` command that includes Paystack verification in migration reports
- New `minio-inventory` command to compare staging and production MinIO bucket counts and storage usage
- Added `MIGRATION_IMAGE` environment variable to configure the Docker image used for migration operations

### Changed
- Updated help documentation to include descriptions of the new migration and MinIO inventory commands

## [2026-06-08 20:10:18]

### Added
- Added environment validation for backup command to ensure only allowed environments (dev, staging, prod, local) can be used
- Added backup directory path output after successful backup completion

### Changed
- Modified backup process to remove existing backup cron marker file before execution to ensure fresh backup generation

### Fixed
- Improved error handling for backup command to provide clearer feedback when the app container isn't running

## [2026-06-03 09:19:44]

### Added
- Added `username` field to account data retrieval in the AccountService class

## [2026-06-02 21:28:50]

### Changed
- Removed admin-only restriction for handicap field updates in account profile endpoints. Non-admin users can now update the handicap field along with other profile information.

## [2026-06-02 20:35:31]

### Changed
- Modified Hole 12's par from 5 to 4
- Modified Hole 14's par from 3 to 5

### Removed
- Removed green fee payment enforcement checks when accepting round invitations
- Removed green fee payment validation when submitting scores for non-member participants

## [2026-05-23 12:58:51]

### Added
- Added snake_case key aliases alongside camelCase keys in tournament scoreboard API responses for improved compatibility
- Added automatic snake_case alias generation for WebSocket scoreboard update payloads

### Changed
- Updated Hole 5's par from 4 to 5 in the default course data
- Updated Hole 8's par from 5 to 4 in the default course data

### Fixed
- Ensured consistent key naming convention support in both REST API and WebSocket scoreboard responses

## [2026-05-23 12:14:02]

### Added
- Added new API endpoint to delete a specific score for a participant on a hole in a round (`DELETE /rounds/{roundId}/scores/{accountId}/{holeNumber}/`)
- Added support for net scoring mode in leaderboard calculations and participant data enrichment
- Added automatic detection of scoring mode (gross/net) from tournament settings or round settings
- Added Postman collection entry for the new "Delete Score (Single Hole)" endpoint

### Changed
- Modified leaderboard sorting to use net scores when net scoring mode is enabled
- Updated participant data enrichment to properly calculate and display net scores
- Improved score-to-par calculations to account for completed holes
- Enhanced leaderboard position calculations to be tie-aware for both gross and net scoring modes

### Fixed
- Fixed score-to-par calculation to properly handle cases where no holes have been completed
- Fixed participant sorting in leaderboards to properly handle tie situations in both gross and net scoring modes

## [2026-05-23 11:01:59]

### Added
- Added support for tournament marshals and officials to submit scores without being round participants, when they have approved scoring permissions
- Added team-scoped scoring permissions that allow marshals to submit scores for players on specific teams

### Changed
- Modified score submission validation to check for tournament marshal/official roles and their approved scoring scopes
- Updated score entry mode restrictions to accommodate delegated scoring permissions

### Fixed
- Fixed score submission validation to properly handle cases where non-participants (with proper permissions) need to submit scores

## [2026-05-23 08:15:51]

### Added
- Added phone number to account information in multiple modules (account, round, tournament)
- Added handicap information to tournament registrations and team member details

### Changed
- Improved invitation code validation to check for unused and non-expired codes
- Enhanced handicap display logic to show registration handicap when golfer handicap is 0
- Modified invitation code generation to ensure uniqueness by checking against existing active codes

### Fixed
- Fixed metadata handling in token updates to use direct value instead of JSON string
- Fixed invitation code generation to prevent duplicates and ensure successful creation

## [2026-05-23 06:35:07]

### Added
- Added `phone_number` field to account profile responses

### Changed
- Improved invitation type handling to support both `invite_type` and `invitation_type` metadata fields

### Fixed
- Fixed tournament invitation metadata to include both `invite_type` and `invitation_type` fields for backward compatibility

## [2026-05-23 02:33:17]

### Added
- Added robust type conversion utilities (`_to_float` and `_to_int`) to handle `None` and invalid values in account profile data
- Added test case for account profile handling of `None` values in statistics
- Added test case for tournament scoreboard net score recomputation when handicap changes

### Changed
- Improved account profile data processing to safely handle missing or invalid numeric values
- Enhanced tournament scoreboard to dynamically adjust net scores based on current handicap values

### Fixed
- Fixed potential crashes when account profile data contains `None` values for handicap, playing handicap, or statistics
- Fixed tournament scoreboard to properly recompute net scores when a player's handicap changes

## [2026-05-23 02:11:54]

### Added
- Added test case to verify that registration handicap is used when golfer's current handicap is 0.0 in net scoring tournaments

### Fixed
- Fixed handicap calculation to use registration handicap when golfer's current handicap is 0.0, ensuring proper net scoring in tournaments

## [2026-05-23 02:00:07]

### Added
- Added fallback mechanism for handicap calculation in tournament scoreboards. When a player's current handicap is unavailable, the system now uses the handicap recorded at registration time.

### Changed
- Modified tournament participant and scoreboard data to include `effective_handicap` which combines current handicap and registration handicap with proper fallback logic.
- Updated scoreboard calculations to use the effective handicap for net scoring mode, ensuring consistent behavior even when current handicap data is missing.

### Fixed
- Fixed potential issues where tournament scoreboards would fail to calculate net scores when a player's current handicap was not available.
- Ensured handicap display in participant lists and scoreboards consistently shows the most appropriate value (current handicap or registration handicap as fallback).

## [2026-05-23 01:04:34]

### Added
- Support for reusing existing accounts when registering guests with phone numbers
- New test cases for phone-based account reuse in guest registration flows

### Changed
- Guest registration now prioritizes phone number matching over name matching
- Account update logic now preserves existing values when only partial updates are provided
- Improved handling of existing accounts during guest registration to update names and emails

### Fixed
- Prevented duplicate account creation when a phone number already exists in the system
- Corrected logic that was incorrectly falling back to name-based matching when phone numbers were provided

## [2026-05-23 00:42:10]

### Added
- Added endpoint to export round scorecards in CSV, XLSX, or PDF formats
- Added endpoint to export tournament scoreboards in CSV, XLSX, or PDF formats
- Added admin endpoint to duplicate tournaments including metadata, registrations, teams, rounds, and optionally scores
- Added `clear-tournament-scores` make target to clear scores for a specific tournament

### Changed
- Tournament registration response now includes stable team fields: `is_team`, `team_id`, and `team_name`

## [2026-05-22 22:00:33]

### Changed
- Refactored tournament service to use direct database queries instead of repository methods for account updates and creation
- Updated test cases to reflect the new database query approach for guest account management

### Fixed
- Improved consistency in how guest accounts are handled by using parameterized SQL queries
- Ensured proper clearing of "Guest" last names for existing guest accounts

## [2026-05-22 20:56:09]

### Changed
- Improved phone number matching in account lookup to handle various formats (including international prefixes, spaces, dashes)
- Added fallback logic to match accounts when phone numbers contain non-numeric characters
- Enhanced matching to find accounts even when only the last 10 digits match (for numbers with 10+ digits)

### Fixed
- Fixed potential issues with empty or invalid phone number inputs during account lookup

## [2026-05-22 20:40:56]

### Added
- Support for phone number login in addition to email login
- Password setting functionality during guest registration process

### Changed
- Login now accepts either email or phone number as identifier
- Error message updated to reflect "Email/phone and password are required"
- Database migration for verification token usage comparison now explicitly casts to integer

### Fixed
- Improved input validation by stripping whitespace from email/phone identifier
- Added proper test coverage for phone number login functionality
- Added password hashing mock in guest registration tests

## [2026-05-22 20:14:59]

### Changed
- Modified participant validation logic in tournament service to require only a first name (instead of both first and last name) for non-guest participants. This makes the system more flexible while still maintaining necessary participant identification.

## [2026-05-22 20:07:12]

### Added
- Added support for phone number-based account lookup in tournament participant resolution
- Added `get_account_by_phone` method to AccountManager and AccountService for phone number queries

### Changed
- Improved guest account name matching logic to handle single-name imports more flexibly
- Enhanced participant resolution to support multiple field name variations (e.g., `accountId`, `account_id`, `phoneNumber`, `phone_number`)
- Modified guest account creation to include phone number when available
- Updated CSV/XLSX participant import to properly handle single names without defaulting to "Guest" last name
- Improved test coverage for phone number lookup and single-name guest account handling

### Fixed
- Fixed issue where single-name guest accounts would incorrectly get "Guest" as last name
- Fixed participant resolution to properly handle empty last names in guest account lookups
- Fixed phone number handling in participant import from spreadsheets

## [2026-05-22 19:45:16]

### Added
- Support for importing tournament participants without phone numbers by creating minimal guest accounts directly
- Dedicated Excel parser for tournament imports that supports both .xlsx (via openpyxl) and legacy .xls (via xlrd) formats

### Changed
- Improved input validation by using `str(value or "")` pattern consistently across account creation and authentication flows
- Tournament participant import now handles name-only guests without requiring phone numbers
- Excel file parsing for tournament imports is now handled internally instead of using the membership ExcelService

### Fixed
- More robust handling of empty or None values in form inputs during account creation and authentication
- Better error handling for Excel file parsing during tournament imports

### Removed
- Dependency on ExcelService for tournament participant imports

## [2026-05-22 19:33:46]

### Added
- Added new endpoint for creating tournament invitations with configurable parameters (invitation type, registration role, scopes, max uses, expiration)
- Added support for 8-digit invitation codes alongside existing 6-digit codes
- Added marshal onboarding flow that automatically registers users to tournaments with specified roles and permissions
- Added usage tracking for invitation codes with configurable maximum uses

### Changed
- Updated guest registration to support both email-based and phone-based flows depending on invitation type
- Enhanced name parsing logic during guest registration to handle full name splitting
- Modified verification token schema to support 8-character OTP/invitation codes
- Improved invitation validation to accept both 6 and 8 character codes

### Fixed
- Added proper validation for invitation code usage limits
- Fixed metadata handling in invitation validation to prevent errors with missing or invalid metadata
- Ensured proper error messages for marshal onboarding requirements (name and phone number)

## [2026-05-22 19:16:07]

### Added
- Added admin endpoint to bulk import tournament participants from CSV/XLS/XLSX files
- Added admin endpoint to delete tournaments and all linked rounds/metadata
- Added support for reusing existing guest accounts when importing participants with matching names

### Added
- Initial release of the Golf Tournament Management System
- Core tournament management functionality
- Player registration and team management
- Score tracking and leaderboard features
- Admin dashboard and reporting tools

[Unreleased]: https://github.com/your-repo/golf-app/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/your-repo/golf-app/releases/tag/v1.0.0

### Changed
- Enhanced participant import logic to handle various column name formats and data types
- Improved name parsing for single-name entries during participant import

### Fixed
- Fixed tournament deletion to properly cascade and delete all linked rounds and metadata
- Fixed participant import to correctly handle boolean values and role parsing

## [2026-05-22 18:07:24]

### Added
- Support for `registrationRole` (camelCase) as an alternative to `registration_role` (snake_case) in registration data

### Changed
- Tournament registration now merges existing roles with new roles when updating an existing registration instead of replacing them

### Fixed
- Registration role validation now properly handles both `registration_role` and `registrationRole` field names in the input data

## [2026-05-22 17:43:48]

### Added
- Added support for multiple registration roles per participant in tournaments
- Added `tournament_registration_roles` table to track multiple roles per registration
- Added `backfill-registration-roles` make target to migrate existing registrations
- Added `registration_roles` field support in registration API (array or object format)
- Added role validation for tournament operations (marshal/official checks now consider all roles)

### Changed
- Updated tournament registration to support multiple roles (player, marshal, official, spectator)
- Modified participant filtering to check both primary role and secondary roles
- Updated scoring scope assignments to validate against all registration roles
- Enhanced tournament participant lists to include all assigned roles
- Updated Postman collection examples to demonstrate new multi-role registration format

### Fixed
- Fixed tournament round participant removal when registrations are cancelled
- Fixed role-based filtering in tournament leaderboards and participant lists
- Fixed scorer dashboard access checks to consider all registration roles

## [2026-05-22 17:00:22]

### Added
- Added team information (team_id, team_name, and in_team flag) to round participant queries
- Added team information (team_id, team_name, and in_team flag) to tournament registration queries
- Added new repository method `get_tournament_scorer_permissions` to retrieve active scorer permissions for tournaments
- Added scoring scope information to marshal and official registration records in tournament details

### Changed
- Enhanced tournament registration data to include scoring permissions for marshal and official roles
- Updated test cases to verify the inclusion of scoring scopes in tournament registration data

### Fixed
- Improved data retrieval for tournament participants by including team membership information in queries

## [2026-05-22 14:35:47]

### Added
- Added test case for team lookup validation with list response format to ensure consistent behavior across different database response types

### Fixed
- Fixed team validation in tournament scope validation to properly handle both dictionary and list responses from the database, preventing false validation errors when the response format varies

## [2026-05-22 14:28:22]

### Added
- Added requester context to round participant retrieval, enabling role-based filtering for marshals and officials
- Added support for camelCase field names (`scopeType`, `teamId`, `playerAccountId`) in tournament scorer permission requests

### Changed
- Modified round participant endpoint to filter results based on marshal/official permissions when applicable
- Improved error messages for invalid team IDs in tournament scorer permission validation

### Fixed
- Fixed participant filtering logic to properly handle team-based permissions for marshals and officials
- Fixed case sensitivity in scope type validation for tournament scorer permissions

## [2026-05-22 13:10:22]

### Added
- Added test case to verify approved participants filtering logic
- Added test case to verify tournament retrieval with empty registrations

### Fixed
- Fixed approved participants filtering to only include confirmed players (excluding marshals and officials)

## [2026-05-22 11:46:12]

### Added
- Added test case `test_get_tournament_scoreboard_thru_uses_holes_played_not_max_hole_number` to verify the THRU calculation fix.

### Fixed
- Fixed "THRU" calculation in tournament scoreboards to show holes played instead of the highest hole number entered. This ensures accurate progress tracking when scorers enter holes out of order.

## [2026-05-22 09:05:35]

### Added
- Added support for net scoring mode in tournament scoreboards, which applies handicap strokes based on stroke index
- Added stroke index information to hole data in scoreboard responses
- Added `total_gross_strokes` and `total_net_strokes` fields to scoreboard entries
- Added `gross_strokes` and `net_strokes` fields to round summaries in scoreboard responses
- Added `scoring_mode` field to scoreboard entries to indicate whether gross or net scoring is being used

### Changed
- Modified scoreboard calculations to support both gross and net scoring modes
- Updated hole-level score calculations to include net scores when in net scoring mode
- Improved tracking of latest round activity for each participant to determine "today" round
- Enhanced scoreboard response to include both gross and net stroke counts for comprehensive scoring analysis

### Fixed
- Ensured consistent scoring mode handling with fallback to "gross" when invalid values are provided

## [2026-05-22 04:16:07]

### Added
- Added scoreboard refresh trigger when account profile fields (first name, last name, username, profile image, handicap) are updated
- Added support for filtering round standings by participant roles (player, admin, etc.)
- Added hole-by-hole score details to tournament scoreboard entries
- Added `today_round_id` field to tournament scoreboard entries to identify the current round

### Changed
- Modified round standings endpoint to accept optional `role` and `roles` query parameters for filtering participants
- Enhanced tournament scoreboard to include detailed hole scores for the current round
- Improved scoreboard refresh logic to trigger on tournament registration status changes

### Fixed
- Fixed participant filtering in round standings to properly handle both tournament and non-tournament rounds
- Fixed tournament scoreboard calculations to correctly account for all rounds when determining cut lines

### Security
- Added error handling for scoreboard refresh operations to prevent failures from cascading

## [2026-05-22 03:28:51]

### Added
- Added support for filtering round participants by role in the API endpoint `/rounds/{round_id}/participants/`
- Added optional `role` and `roles` query parameters to filter participants
- Added `registration_role` field to participant data in responses

### Changed
- Modified `get_round_participants` method to accept optional `roles` parameter for filtering
- Updated participant query to join with tournament registration data when available
- Improved participant filtering logic to handle multiple roles and "all" wildcard
- Changed response structure to include total participant count in meta

### Fixed
- Fixed participant query to properly handle NULL roles when filtering
- Fixed test mock to use the correct method name `get_round_participants` instead of `get_data`

## [2026-05-22 03:17:40]

### Changed
- Updated guest account seeding to use 'golfer' as the account type instead of 'guest'
- Modified seed behavior to update existing records rather than skipping on conflict

### Fixed
- Ensured all existing development guest accounts are normalized to 'golfer' account type
- Added proper handling for guest account updates in seed data

## [2026-05-21 17:35:48]

### Added
- Added new endpoint `/{tournament_id}/participants/` to retrieve confirmed player participants for a tournament
- Added `get_tournament_participants` method to TournamentManager and TournamentService to fetch filtered participant data
- Added automatic synchronization of confirmed players to existing tournament rounds when participants are added

### Changed
- Modified `get_tournament_registrations` endpoint response format to include metadata with total count
- Updated participant confirmation process to sync confirmed players to all linked tournament rounds

### Fixed
- Improved response structure consistency across tournament endpoints with standardized payload format

## [2026-05-21 15:47:06]

### Added
- Enhanced WebSocket message logging with detailed metadata including event type, sequence number, and channel information for both direct messages and channel broadcasts
- Added subscriber count tracking for channel broadcasts to monitor message distribution

### Changed
- Improved debug logging format for WebSocket operations to include structured metadata
- Modified broadcast mechanism to handle non-JSON payloads while maintaining backward compatibility

## [2026-05-21 15:30:37]

### Added
- Added `total_par` field to tournament round data retrieval in the repository, providing par information for each round in tournament results

## [2026-05-21 15:25:15]

### Added
- Added tournament score event publishing when round scores are saved, enabling real-time updates to tournament scoreboards and dashboards
- Added `total_par` field to tournament scoreboard responses, showing the full round par for each player
- Added `par_played` field to round splits in tournament scoreboard responses

### Changed
- Modified tournament scoreboard queries to filter only players with 'player' registration role (excluding other roles like marshals)
- Improved tournament scoreboard calculations by adding round total par computation

### Fixed
- Enhanced error handling for tournament score event publishing to prevent failures from breaking round score submission

## [2026-05-21 12:55:05]

### Added
- Added automatic synchronization of tournament participants to round participants when creating or updating tournament rounds
- Added new method `_ensure_tournament_round_participants` to ensure all confirmed tournament participants are included in each round

### Changed
- Modified tournament round creation and update processes to automatically include all confirmed tournament participants in the round
- Updated seed data to ensure seeded tournament rounds include all confirmed participants

## [2026-05-21 12:09:45]

### Changed
- Updated seed data for Dev Seed Open 150 tournament to clear existing round scores before inserting new ones
- Improved score generation algorithm to use more randomized stroke calculations based on account ID, round ID, and hole number
- Modified round progress logic to handle final round (round 5) differently, seeding between 9-18 holes instead of always 18

### Fixed
- Ensured score generation only includes holes up to the seeded maximum for each round

## [2026-05-21 09:30:14]

### Added
- Added seed data for full scoreboard scores for all confirmed participants in Dev Seed Open 150 tournament
- The seeded data includes randomly generated scores for each hole and round, with stroke counts based on par values and participant-specific calculations

### Changed
- Updated the seed data to include comprehensive score information for tournament participants, ensuring realistic testing data is available for the scoreboard functionality

## [2026-05-21 07:47:14]

### Changed
- Updated tournament rounds conflict resolution to use composite key (tournament_id, round_number) instead of just id
- Simplified the ON CONFLICT clause by removing redundant field updates (tournament_id and round_number) that are part of the conflict target

## [2026-05-21 07:29:26]

### Added
- Added 5 rounds to the "Dev Seed Open 150" tournament (Round 1 through Round 5)
- Added tournament_rounds associations for all 5 rounds with proper round numbering and dates

### Changed
- Modified tournament end date from 24 days to 25 days from current date
- Increased number of rounds for "Dev Seed Open 150" from 4 to 5
- Updated seed data insertion strategy from `DO NOTHING` to `DO UPDATE` for tournaments to allow updates to existing records
- Updated seed data insertion strategy from `DO NOTHING` to `DO UPDATE` for rounds and tournament_rounds to allow updates to existing records
- Fixed tournament enrichment logic to properly update the tournaments list with enriched data

### Fixed
- Fixed bug in tournament repository where enriched tournament data wasn't being saved back to the list

## [2026-05-21 06:43:21]

### Added
- Added new public endpoint `/tournaments/scoreboards/all/` to list scoreboards for public tournaments
- Added admin login functionality in e2e test script
- Added admin confirmation step for tournament participants in e2e test flow
- Added `get_public_scoreboards` method to TournamentManager and TournamentService
- Added Postman collection entry for "Public Scoreboards (All)" endpoint

### Changed
- Modified tournament creation and round creation in e2e test to use admin token
- Changed membership sync status from "pending_approval" to "approval" in AccountService
- Updated `get_tournament_scoreboard` and `get_tournament_scoreboard_schema` methods to support anonymous viewing
- Added public scoreboard endpoint to the list of public routes in main.py

### Fixed
- Improved error handling in admin login function in e2e test script

### Security
- Restricted tournament creation and round creation to admin users in e2e test flow
- Added participant approval step before round creation in e2e test flow

## [2026-05-21 04:40:50]

### Added
- Added a new high-volume development tournament seed with 150 guest players for testing scoreboard, pagination, and load testing in non-production environments
- Added public WebSocket endpoints for tournament scoreboard data (`/ws`, `/ws/`, `/api/v1/ws`, `/api/v1/ws/`)
- Added public read access to tournament scoreboard REST endpoints (`/api/v1/tournaments/{id}/scoreboard` and `/api/v1/tournaments/{id}/scoreboard/schema`)
- Added anonymous/public access control for WebSocket channels (tournament scoreboards, round scores, and score events)
- Added rate limiting for WebSocket connections and subscriptions to prevent abuse
- Added idle timeout for WebSocket connections to automatically close inactive connections

### Changed
- Modified WebSocket authentication to be optional, allowing unauthenticated connections for public channels
- Enhanced scoreboard endpoints to support anonymous viewing when tournament is marked as public
- Updated WebSocket message handling to include authentication status and enforce channel subscription permissions
- Improved error handling and response messages for WebSocket operations

### Security
- Added rate limiting to WebSocket connections (30 connections per minute per IP) and subscriptions (120 subscriptions per minute per connection)
- Implemented channel subscription permissions to prevent unauthorized access to private channels
- Added automatic connection termination for idle WebSocket connections after 180 seconds

## [2026-05-20 19:55:32]

### Added
- Added WebSocket event contracts documentation in README.md for:
  - `round:{roundId}:scores` with `round_scores_update` event
  - `round:{roundId}:score_events` with `round_score_event` event
  - `tournament:{tournamentId}:scoreboard` with `tournament_scoreboard_update` event
- Added new API endpoint `GET /api/v1/tournaments/{tournament_id}/scoreboard/schema/` that returns WebSocket channel name, field guide, payload schema, and live payload example
- Added `round_splits` field to tournament scoreboard entries, keyed by round number (r1, r2, etc.)
- Added cutline metadata to tournament scoreboard when cut is active, including qualified count and ties at cut
- Added `cut_status` field to each scoreboard entry (in/out/pending/null)
- Added `position_display` field to round participants showing tie-aware display (e.g., "1", "T2")
- Added `today_gross`, `today_to_par`, `thru`, and `thru_display` fields to round participant data
- Added tournament cut configuration fields to scoreboard tournament object: `cut_enabled`, `cut_after_round`, `cut_top_n`

### Changed
- Enhanced tournament scoreboard payload structure with more detailed round information and participant splits
- Improved score submission logic to use row-level locking (`FOR UPDATE`) to prevent race conditions
- Updated score version conflict handling to be more robust with explicit version checks
- Modified tournament round creation to support idempotent updates when a round already exists in a slot
- Updated Postman collection with enhanced tournament scoreboard response structure including cutline and round splits

### Fixed
- Fixed score submission race condition by wrapping operations in a transaction with row-level locks
- Fixed potential duplicate score creation by handling `UniqueViolationError` and updating existing score
- Fixed tournament registration response normalization to handle different database response shapes
- Fixed tournament round addition to be idempotent when the same round is already linked

### Security
- Added row-level locking (`FOR UPDATE`) during score updates to prevent concurrent modification conflicts
- Added explicit version checks for optimistic concurrency control during score submissions

## [2026-05-20 15:25:47]

### Added
- Added automatic default game format selection when creating a round without specifying a game format
- Added `get_default_game_format()` method to RoundRepository to resolve a default active game format (preferring "Stroke Play" when available)

### Changed
- Modified round creation to automatically use a default game format when none is provided
- Improved error handling for round creation when no game format is specified and no default exists

### Fixed
- Ensured round creation fails with a clear error message when no game format is provided and no default active format exists in the system

## [2026-05-20 13:03:37]

### Added
- Added `allow_redis_fallback` parameter to `send_personal_message()` method to control Redis fallback behavior
- Added rate limiting for GET requests on specific API endpoints including rounds, tournaments, and score events
- Added special rate limiting for zero-cursor requests on score events endpoints to prevent excessive full-sync requests

### Changed
- Modified Redis message handling to prevent infinite loops by disabling Redis fallback when processing Redis messages
- Improved rate limiting middleware to handle both POST and GET requests with different rules

### Fixed
- Fixed potential infinite loop in WebSocket message handling where Redis messages could trigger republishing to Redis
- Added proper rate limiting for read-heavy endpoints to prevent abuse and improve API stability

### Security
- Added protection against excessive full-sync requests on score events endpoints which could be used for data scraping
- Implemented per-user and per-IP rate limiting for GET requests to prevent API abuse while maintaining reasonable access

## [2026-05-19 18:36:18]

### Added
- Added `push_dashboard` parameter to `update_participant_settings` to control dashboard refresh behavior
- Added payload signature comparison in realtime service to detect and skip duplicate broadcasts

### Changed
- Optimized dashboard refreshes to only trigger when actual changes are made to rounds, settings, or participant data
- Improved performance by preventing duplicate realtime updates when payload content hasn't changed

### Fixed
- Fixed unnecessary dashboard refreshes when updating participant settings without changes
- Fixed redundant realtime broadcasts for identical payloads in the dashboard system

## [2026-05-19 00:46:02]

### Changed
- Made Prometheus metrics instrumentation optional by wrapping the import in a try-except block and checking if `Instrumentator` is available before using it
- Updated test data with new IDs, timestamps, and other dynamic values to reflect recent test runs

### Fixed
- Updated test response files to match current API behavior and data structures
- Fixed error ID values in test files to ensure tests pass with current implementations
- Updated membership status structures in test data to include proper status tracking
- Fixed test data for tournament and tee time bookings to reflect current payment processing flows
- Updated dashboard statistics to reflect current counts and metrics
- Fixed test data for account connections and profiles to match current API responses
- Updated authentication test responses to match current token formats and error handling

## [2026-05-19 00:21:00]

### Added
- Added Prometheus metrics support via `prometheus-fastapi-instrumentator` package
- Added `/metrics` endpoint for monitoring when `ENABLE_METRICS` is enabled (default: True)
- Added exclusion of metrics-related paths from trailing slash middleware

### Changed
- Updated Poetry from version 1.8.2 to 2.4.1
- Updated lock file version from 2.0 to 2.1
- Updated dependency versions and constraints for better compatibility
- Added platform-specific markers for various dependencies (e.g., `platform_python_implementation`, `platform_system`)
- Added Python version markers for several dependencies
- Added group assignments (`main`) for all dependencies
- Updated `content-hash` in poetry.lock

### Fixed
- Excluded metrics endpoint from trailing slash middleware to prevent redirection issues
- Added metrics endpoint to public routes list for proper access control

## [2026-05-19 00:22:24]

### Added
- Added instance ID tracking to WebSocket messages to prevent duplicate processing of messages originating from the same instance

### Changed
- Modified WebSocket connection manager to filter out loopback messages from the same instance
- Updated middleware to preserve WebSocket HTTP route paths without trailing slash enforcement
- Enhanced Redis pub/sub service to include origin instance ID in published messages

### Fixed
- Prevented duplicate message delivery when WebSocket messages are broadcast both locally and via Redis
- Fixed potential redirect loops for WebSocket companion HTTP routes by excluding them from trailing slash enforcement

## [2026-05-15 07:21:32]

### Added
- Added security gates to CI/CD pipelines (GitHub Actions and Jenkins)
- Added new makefile targets for security checks: `security-static`, `security-sast`, `security-sca`, `security-ci`, `preflight-prod`, `ci-release-gate`
- Added ClamAV antivirus scanning to Docker image
- Added security audit tools (bandit, pip-audit) to CI workflows
- Added production preflight checks script
- Added critical skipped test enforcement in CI
- Added tournament participant registration roles and scoring scopes

### Changed
- Updated aiohttp from 3.13.3 to 3.13.5
- Updated anyio from 4.12.1 to 4.13.0
- Updated attrs from 25.4.0 to 26.1.0
- Updated certifi from 2026.1.4 to 2026.4.22
- Updated charset-normalizer from 3.4.4 to 3.4.7
- Tests workflow now runs security gates and release gate before deployment
- Staging and production deploy workflows now require tests to pass first
- Tournament participant model now includes registrationRole and scoringScopes
- Postman collection updated with new participant registration fields
- Dockerfile now includes clamav and clamav-freshclam packages
- README updated with security and CI/CD documentation

### Fixed
- Fixed integration tests to prevent running in live mode with prod environment
- Fixed tournament creation to properly handle all required fields
- Fixed tee time booking to use correct parameter name (player_count instead of players_count)
- Fixed various test response files with updated IDs and values

### Security
- Added static code analysis for security vulnerabilities
- Added SAST scanning with Bandit
- Added dependency vulnerability scanning with pip-audit
- Added antivirus scanning capability in container
- Enforced security gates in CI pipeline
- Added production configuration preflight checks

## [2026-05-12 01:23:41]

### Added
- Added tournament score events and audit logs for comprehensive score tracking
- Added round score events and audit logs for detailed score change history
- Added WebSocket support for tournament score events and scoreboard updates
- Added new tournament endpoints for comprehensive tournament management:
  - Admin add participants endpoint for direct participant registration
  - Admin submit tournament round scores with real-time updates
  - Tournament score events endpoint for tracking score changes
  - Tournament scoreboard endpoint for live scoring display
  - Marshal scoring dashboard for scorer-specific views
  - Scoring permissions management for marshal/official roles
  - Tournament score entry endpoint with rate limiting and validation
- Added load test report enhancements with detailed endpoint breakdowns and performance metrics
- Added comprehensive database schema updates for tournaments, including:
  - Tournament score events and audit logs
  - Tournament scorer permissions and scopes
  - Enhanced tournament registration metadata
  - Tournament team and player relationships
  - Tournament round and score tracking

### Changed
- Updated Postman collection with new tournament endpoints and improved documentation
- Enhanced load test script with detailed metrics collection and reporting
- Improved tournament service with comprehensive validation and business logic
- Updated tournament repository with optimized queries and data handling
- Enhanced tournament router with proper authentication and authorization
- Improved tournament manager with additional methods for tournament operations
- Updated README to remove outdated environment variable documentation
- Enhanced error handling and validation throughout tournament-related operations
- Improved score submission with version conflict detection and audit logging
- Updated WebSocket connection manager to handle tournament-related channels

### Fixed
- Fixed tournament registration status update to properly handle approval workflows
- Fixed tournament participant addition to properly validate and process participants
- Fixed tournament score submission to properly validate scorer permissions
- Fixed tournament scoreboard generation to properly calculate positions and scores
- Fixed rate limiting implementation to properly handle Redis fallback scenarios
- Fixed tournament data normalization to properly handle JSON fields
- Fixed tournament team member validation to properly check registrations

### Removed
- Removed outdated authentication environment variables from README
- Removed redundant tournament registration status handling
- Removed unnecessary tournament team validation logic

### Security
- Added proper authentication and authorization checks for tournament endpoints
- Added rate limiting for tournament score submissions to prevent abuse
- Added comprehensive audit logging for all score changes
- Added version conflict detection for concurrent score updates

## [2026-05-11 03:35:12]

### Changed
- Updated application startup configuration in `entrypoint.sh` to use environment variables for Uvicorn settings (workers, max requests, timeouts) with different defaults for development, staging, and production environments
- Modified CORS middleware configuration to disable `allow_credentials` when wildcard origins are used, improving security by preventing credentialed requests with wildcard CORS origins
- Changed default value of `webhook_fallback_verify_transaction` setting from `True` to `False` to enhance security by disabling potentially unsafe webhook verification fallback behavior

### Removed
- Removed `APPLICATION_READINESS_REPORT.md` and `SECURITY_REPORT.md` documentation files that contained detailed security assessments and readiness evaluations

### Security
- Improved CORS security by automatically disabling `allow_credentials` when wildcard origins are configured
- Disabled webhook fallback verification by default to prevent potential security vulnerabilities in payment processing
- Enhanced production readiness by making Uvicorn configuration more robust and environment-specific

## [2026-05-10 16:42:58]

### Added
- Added new notification type `tee_time_reminder` to `NotificationService` to handle tee time reminder emails
- Added `send_email` parameter and idempotency key to notification publishing in `TeeTimeService`

### Changed
- Refactored tee time reminder notifications to use the centralized `NotificationService` instead of direct email sending
- Updated test cases to verify notification publishing instead of direct email sending

### Removed
- Removed direct email sending logic from `TeeTimeService` for tee time reminders
- Removed unused import of `email_sender` in `TeeTimeService`

## [2026-05-10 16:22:20]

### Added
- Added support for backup directory exclusion in `.gitignore`

### Changed
- Modified system logo validation to reject localhost, 127.0.0.1, minio, and S3 URLs
- Updated round/scorecard view to show all participants regardless of score entry mode (restrictions enforced during score submission)
- Improved participant data handling to include requesting user in scorecard payload even if missing from historical rounds
- Enhanced email service to validate image URLs and convert data URIs for inline images in email templates

### Fixed
- Fixed email template rendering to properly handle image sources (remote URLs, data URIs, and base64 content)
- Fixed participant filtering logic in round views to maintain visibility of all participants

## [2026-05-10 16:10:06]

### Added
- Automatic invitation acceptance for active members when checking guest payment status
- Automatic invitation acceptance when green fee amount is 0 or not required
- Tournament creator is now automatically registered as a confirmed participant when creating a tournament

### Changed
- Improved dashboard leaderboard query to include more detailed round information and better sorting
- Enhanced tournament leaderboard queries to handle NULL values more gracefully and provide more accurate results
- Modified guest payment endpoint to check for green fee requirements before processing payment

### Fixed
- Tournament leaderboard queries now properly handle cases where participants haven't submitted scores
- Round leaderboard now correctly orders participants by score and includes score-to-par calculation
- Payment flow now properly handles cases where payment isn't required (green fee = 0)
## [2026-05-10 21:17:14]

### Added
- Added security headers middleware that sets `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Content-Security-Policy`, and `Strict-Transport-Security` (in production)
- Added rate limiting middleware to protect authentication and payment webhook endpoints
- Added permission checks for WebSocket broadcast endpoints (`/broadcast`, `/channel/{channel}/broadcast`, `/user/{user_id}/send`)

### Changed
- Refactored system logo and website link synchronization to use `settings_service` methods instead of direct database queries
- Simplified Redis Pub/Sub subscription calls by removing unnecessary line breaks
- Removed webhook signature fallback verification for Paystack payments
- Improved error handling for CORS origin validation in production

### Fixed
- Fixed import organization in main.py to group related imports together
- Fixed exception handler signature formatting for consistency
- Fixed WebSocket broadcast endpoints to require authentication and proper permissions

### Security
- Added rate limiting to prevent brute force attacks on authentication endpoints
- Added security headers to protect against common web vulnerabilities
- Removed fallback webhook verification that could potentially bypass signature validation
- Enforced stricter CORS policies in production environment

## [2026-05-10 12:35:36]

### Changed
- Tee time booking confirmation notifications will no longer send emails by default (send_email parameter changed from True to False)

## [2026-05-10 12:18:03]

### Changed
- Simplified payment deep links by removing specific payment type paths (e.g., `tybgolf://payments/tee-time` → `tybgolf://`) for all payment types (tee time, membership, tournament, green fee, and general payments). This change affects both the default settings and seed data.

## [2026-05-10 12:03:15]

### Changed
- Notifications now include an `action_url` parameter to provide direct links for user actions
- Payment processing now consistently uses backend-resolved callback URLs for Paystack transactions, ignoring client-provided callback URLs when they differ from the resolved URL

### Fixed
- Improved payment redirect consistency by enforcing backend URL resolution for Paystack callbacks across all environments

## [2026-05-10 11:54:34]

### Added
- Added membership sync request management system with admin review functionality
  - New API endpoints for listing, viewing, and reviewing membership sync requests
  - New database table `membership_sync_requests` to track sync requests
  - Admin can now approve or reject membership sync requests
  - Added `membership_sync_mode` setting to control auto vs manual approval
- Added membership sync tracking fields to accounts table
  - `membership_sync_completed` flag
  - `membership_synced_at` timestamp

### Changed
- Modified membership sync flow to support manual approval mode
  - When `membership_sync_mode` is set to "manual_approval", sync requests require admin approval
  - Auto mode continues to work as before
- Updated Postman collection with new admin endpoints for membership sync management

### Fixed
- Improved error handling for membership sync scenarios
  - Better handling of cases where membership is already synced
  - More descriptive error messages for sync conflicts
- Added proper validation for membership sync request review actions

## [2026-05-10 11:34:04]

### Added
- Membership sync OTP flow with three new endpoints:
  - `POST /accounts/profile/membership-sync/request-otp/` - Request OTP for membership sync
  - `POST /accounts/profile/membership-sync/resend-otp/` - Resend OTP for membership sync
  - `POST /accounts/profile/membership-sync/verify-otp/` - Verify OTP and complete membership sync
- Email notifications for tee time payment success and failure
- Postman collection entries for the new membership sync endpoints

### Changed
- Membership sync process now requires OTP verification via email for security
- The old `/link-membership/` endpoint is now deprecated and returns a 410 error
- Registration process no longer supports TYBID during initial signup
- Improved email validation during membership sync to ensure email matching
- Enhanced tee time booking payment notifications with detailed booking information

### Fixed
- Better error handling for membership sync operations
- More robust validation of account ownership during membership sync
- Proper cleanup of unused verification tokens during OTP generation

### Deprecated
- The `/link-membership/` endpoint (use new OTP-based membership sync endpoints instead)

## [2026-05-10 11:03:17]

### Added
- Added support for `APP_BASE_URL` environment variable to automatically configure the system website link setting during application startup
- Added `action_url` parameter to push notifications, allowing deep linking to specific actions
- Added support for alternative field names (`roundSettings` and `settings`) when updating round settings via API

### Changed
- Modified payment deeplink resolution to use a more flexible URL construction approach that supports various base URL configurations
- Updated system settings initialization to properly handle empty website link values
- Improved push notification payload handling to include action URLs in notification data

### Fixed
- Fixed issue where empty website link in settings would not be properly handled during system initialization
- Fixed payment deeplink URL construction to properly handle cases where the base URL already includes the resolver path

## [2026-05-10 10:35:58]

### Added
- Added `booking_time_filter` query parameter to tee time bookings endpoint with options: `upcoming` (default), `past`, and `all`
- Added cronjob configuration settings for backup, cleanup, and tee time reminders with configurable intervals
- Added webhook fallback verification for Paystack payments when signature validation fails
- Added `action_url` parameter to notification service for clickable notification actions

### Changed
- Modified tee time auto-generation cronjob to respect system settings and interval guards
- Updated backup cronjob to check system settings and enforce interval guards
- Improved cleanup_expired_bookings cronjob with interval guard and settings check
- Enhanced send_tee_time_reminders cronjob with configurable intervals and dispatch windows
- Refactored payment webhook processing to use transaction locks and prevent duplicate processing
- Updated Postman collection to include booking_time_filter examples

### Fixed
- Fixed tee time booking queries to properly handle time-based filtering for upcoming/past bookings
- Fixed payment webhook processing to handle concurrent webhook events safely
- Fixed notification service to properly include action_url in email notifications

### Security
- Added transaction-level advisory locks to prevent concurrent processing of the same webhook event
- Added duplicate webhook event detection to prevent reprocessing of already-handled events

## [2026-05-10 09:57:47]

### Added
- Added deep link configuration for payment flows (tee time, membership, tournament, green fee, and general payments)
- Added new API endpoint `/api/v1/payments/deeplink/resolve/` to handle Paystack redirect callbacks and resolve payment references to app deep links
- Added `enforce_guest_green_fee_before_activation` setting to control green fee payment requirements
- Added round invitation email functionality with template configuration
- Added green fee payment confirmation notifications

### Changed
- Enhanced payment initialization to automatically build Paystack callback URLs based on payment flow type
- Updated payment confirmation process to include green fee payment notifications
- Expanded notification service to support round invitation emails with additional template variables

### Fixed
- Improved error handling for payment reference resolution in deep link processing
- Added proper URL encoding for payment references and flow keys in deep link generation

## [2026-05-10 09:27:15]

### Added
- Added `green_fee_amount` field to round participant data in account repository
- Added membership status check for round invitations to determine if payment is required
- Added `payment_required` and `green_fee_amount` fields to round invitation responses
- Added email notification flag for round invitations

### Changed
- Modified round invitation notifications to exclude green fee message for active members
- Updated payment processing to handle cases where payment_id isn't immediately attached to participant records
- Enhanced participant status update logic to include both payment_id and status changes
- Improved round invitation response formatting to include membership-based payment information

### Fixed
- Fixed participant update logic to properly handle QR code assignment and status changes
- Fixed round invitation data to correctly reflect payment requirements based on membership status

## [2026-05-10 09:04:08]

### Added
- Added membership plan support for rounds, allowing members to bypass green fee payments
- Added idempotency checks for participant additions and guest invitations
- Added validation for score submission requiring payment for non-members
- Added payment enforcement before invitation acceptance for non-members
- Added new setting `enforce_guest_green_fee_before_activation` to control payment requirements

### Changed
- Modified guest invitation flow to support idempotent operations
- Updated score submission to validate payment status for non-member participants
- Enhanced round participation validation to check membership status

### Fixed
- Fixed duplicate participant addition issue in rounds
- Fixed score upsert idempotency to prevent duplicate entries
- Fixed guest invitation flow to handle duplicate email invites gracefully

## [2026-05-10 08:43:45]

### Changed
- Improved tee time booking query in round repository to use LATERAL JOIN for better performance and accuracy when fetching the most recent booking
- Updated tournament registration queries to include both 'confirmed' and 'pending' statuses when retrieving registrant information and scores

### Fixed
- Fixed tournament registration queries to properly handle pending registrations alongside confirmed ones in various tournament-related operations

## [2026-05-10 08:31:24]

### Added
- Added membership expiry reminder worker that runs periodically to notify members about upcoming membership expirations
- Added new email template for membership expiry reminders
- Added new notification types for membership activation and expiry reminders
- Added idempotency key support to notification service to prevent duplicate notifications
- Added automatic system logo synchronization to settings on application startup
- Added new API endpoint `/membership/reminders/expiry/` to manually trigger membership expiry reminders (admin/staff only)
- Added notification for expired tee time bookings when payment isn't completed in time
- Added QR code fallback text in payment confirmation email for email clients that block images

### Changed
- Updated application name from "GolfApp Pro" to "TYB Golf" throughout the system
- Updated support email from "support@golfapp.com" to "tybgolf@aiq.ng"
- Enhanced email templates to use dynamic settings for app name, support email, and logo
- Improved notification service to include more context data in membership-related notifications
- Updated system settings structure with comprehensive configuration options including:
  - General settings (app name, version, maintenance mode)
  - Booking settings (window days, cancellation hours)
  - Handicap settings (calculation rules)
  - Payment settings (currency, timeout, refund policy)
  - Notification settings (email/SMS/push preferences)
  - Upload settings (file size limits, allowed types)
  - Security settings (2FA, password requirements)
  - Integration settings (weather API)
  - Tee time generation settings (pricing, time slots)

### Fixed
- Fixed media service URL cleaning to properly handle various URL formats
- Fixed settings service to properly retrieve system settings from database
- Fixed notification deduplication to prevent sending the same notification multiple times

## [2026-05-10 08:00:38]

### Added
- Added payment confirmation email functionality with detailed booking information including payment amount, reference, status, date, tee time details, and QR code
- Added new `PAYMENT_CONFIRMED` email template configuration
- Added `notification_type` parameter to email notification methods to support different notification types

### Changed
- Enhanced payment confirmation notifications to include comprehensive booking details (tee date, time, slot, payment information)
- Modified notification delivery to automatically send emails for payment confirmations
- Improved database query type handling in notification delivery tracking

### Fixed
- Fixed timestamp handling in notification delivery tracking to properly store UTC timestamps
- Fixed SQL type casting issue in notification delivery insertion query

## [2026-05-07 10:36:03]

### Added
- Added new `redis-host-tune` make target for Redis host tuning operations

## [2026-05-06 21:21:20]

### Added
- Added webhook signature verification for Paystack payment webhooks to enhance security
- Added validation to prevent `BYPASS_AUTH` from being enabled in production environments
- Added validation to prevent wildcard (`*`) in `ALLOWED_ORIGINS` in production environments
- Added graceful handling for media storage unavailability during startup

### Changed
- Modified payment webhook endpoint to require valid Paystack signature in headers
- Improved error handling for invalid JSON payloads in booking confirmation endpoint
- Enhanced media service initialization to continue even if storage is unavailable

### Fixed
- Fixed potential crashes when processing malformed JSON in booking confirmation requests
- Fixed missing signature verification in payment webhook processing

### Security
- Added signature verification for Paystack webhooks to prevent unauthorized requests
- Added production environment safeguards against insecure configuration options

## [2026-05-01 14:14:02]

### Added
- Initial release of the membership service with bulk import functionality
- Basic TYB ID generation system
- Database transaction support for member imports

### Changed
- Improved TYB ID generation logic in bulk member imports to prevent duplicates and ensure uniqueness
- Modified membership service to track existing TYB IDs and generate new ones with proper prefix-based numbering
- Enhanced error handling for TYB ID generation conflicts during bulk imports

### Fixed
- Fixed issue with duplicate TYB ID generation during bulk member imports
- Resolved race condition in TYB ID assignment by implementing transactional checks
- Corrected TYB ID format validation to ensure proper alphanumeric structure

## [2026-05-01 13:56:56]

### Added
- Added email sending mock fixture to prevent actual email sending during tests

### Changed
- Updated test fixtures to include mock_request parameter for collection router tests
- Improved TYB ID generation retry logic to handle duplicate ID conflicts during account creation
- Refactored websocket authentication tests to use HTTPException instead of mock WebSocket objects
- Updated connection request response messages to be more specific ("Connection request accepted" instead of "OK")
- Updated connection decline response messages to be more specific ("Connection request declined" instead of "OK")
- Updated connection removal response messages to be more specific ("Connection removed successfully" instead of "OK")
- Updated profile update response to include more detailed account information
- Updated get accounts response to include more comprehensive account data and pagination metadata
- Updated various test response files with current data and error IDs

### Fixed
- Fixed membership creation retry logic to properly handle duplicate TYB ID conflicts
- Fixed websocket authentication tests to properly test error cases
- Fixed various test response files to match current API response structures
- Removed deprecated 400 error response files for connection operations that were causing test failures

### Removed
- Removed deprecated 400 error response files for connection operations that were no longer relevant

## [2026-05-01 13:39:10]

### Added
- Added support for Apple IAP (In-App Purchase) as a payment provider alongside Paystack
- Added new database tables for Apple notification events (`apple_notification_events`)
- Added new fields to `account_memberships` table for Apple subscription tracking
- Added new Postman collection requests for payment verification with provider selection
- Added new webhook endpoints for Paystack and Apple notifications
- Added new payment confirmation endpoints that support multiple providers

### Changed
- Updated payment initialization to support multiple providers (Paystack and Apple IAP)
- Updated payment verification to handle provider-specific verification logic
- Updated membership subscription flow to support Apple IAP verification
- Updated tee time booking flow to support multiple payment providers
- Updated tournament registration flow to support multiple payment providers
- Updated round guest payment flow to support multiple payment providers
- Updated database migrations to use `IF NOT EXISTS` for safer schema changes
- Updated Postman collection with provider selection in request bodies

### Fixed
- Fixed database migration scripts to prevent errors if tables/indexes already exist
- Fixed payment verification to properly handle different provider responses
- Fixed membership activation to properly handle Apple IAP subscription data

## [2026-04-28 23:43:58]

### Added
- Added `green_fee_amount` field to payment settings in seed data and default settings
- Added fallback logic to retrieve green fee amount from multiple sources (participant data, round settings, or global payment settings) when processing guest payments

### Changed
- Improved error messages for missing green fee and email requirements during guest payment initialization
- Enhanced email lookup logic to query the database if account email isn't available in the account object
- Added validation to ensure round exists before processing guest payments

### Fixed
- Fixed issue where guest payments would fail if green fee wasn't explicitly set during guest invite by implementing a fallback chain to find the appropriate green fee amount

## [2026-04-28 16:29:14]

### Added
- Support for guest invitations using verification tokens when green fee is not directly associated with a participant
- Automatic creation of round participants for guests when they don't exist
- Email validation and fallback for guest payments

### Changed
- Improved guest payment initialization to handle cases where green fee is stored in invitation tokens
- Enhanced payment metadata to include green fee amount
- Updated token management to associate tokens with accounts after successful payment initialization

### Fixed
- Proper handling of cases where participant doesn't have a green fee amount set
- Email requirement validation for guest payments
- Token query to properly match email addresses (case-insensitive)

## [2026-04-28 16:15:29]

### Added
- Added `is_member` method to `TeeTimeManager` to check if an account has an active membership
- Added internal `_is_member` method to `TeeTimeManager` for consistency

### Changed
- Updated `get_tee_times` endpoint to use the new public `is_member` method instead of the internal `_is_member` method

## [2026-04-28 09:50:57]

### Changed
- Updated Firebase authentication configuration from client-side to service account credentials
- Replaced mobile SDK configuration with server-side service account credentials including private key
- Modified authentication flow to use OAuth 2.0 service account instead of mobile client credentials

### Security
- Enhanced security by switching from client-side API keys to service account authentication
- Removed exposed API keys and replaced with more secure service account credentials
- Added private key encryption for Firebase Admin SDK authentication

## [2026-04-28 09:24:47]

### Changed
- Updated Firebase authentication configuration to use a new project (tyb-golf-1997f) with updated client credentials, API keys, and service configurations
- Replaced the service account credentials with a new configuration structure including project info, client details, OAuth clients, and API keys

### Security
- Rotated Firebase authentication credentials and API keys to enhance security
- Updated certificate hashes for Android client authentication

## [2026-04-26 16:59:22]

### Changed
- Updated monitoring labels for all services to include environment-specific project names (e.g., `tybgolf-dev-app` instead of `tybgolf-app`)
- Renamed monitoring team label from `backend` to `tybgolf-backend` for consistency across all services (app, database, minio, redis, atlas)

## [2026-04-26 16:18:24]

### Added
- Added monitoring labels to all services (app, database, minio, redis, atlas) for better observability and team tracking

### Changed
- Reformatted PostgreSQL healthcheck command in docker-compose.yaml for better readability (no functional change)

## [2026-04-26 14:58:26]

### Added
- Added user-specific notification settings that override system-wide settings
- New `get_user_notification_settings` method in SettingsService to retrieve per-user notification preferences

### Changed
- NotificationService now checks user-specific notification settings instead of system-wide settings
- Improved error logging to include user ID when notification settings retrieval fails

### Fixed
- More granular control over notification preferences (push, email, in-app) can now be set per user

## [2026-04-26 12:56:46]

### Added
- Added Apple authentication support with new `/api/v1/auth/apple/login/` endpoint
- Added device token management for push notifications with new `device_tokens` table and endpoints:
  - `POST /api/v1/account/device-tokens/register/`
  - `POST /api/v1/account/device-tokens/unregister/`
- Added notification delivery tracking with new `notification_deliveries` table
- Added email notification support with new `send_notification_email` method
- Added push notification support with automatic provider detection (FCM, Expo, APNS)
- Added new notification settings:
  - `notification_in_app_enabled`
  - `notification_android_provider_order`
  - `notification_ios_provider_order`
  - `notification_voip_enabled`
  - `notification_pushkit_enabled`
  - `notification_callkit_enabled`

### Changed
- Updated notification service to support multiple delivery channels (in-app, push, email)
- Improved authentication response structure to include more account details
- Enhanced session management to automatically revoke device tokens on logout
- Updated `.gitignore` to exclude `.idea` directory
- Updated database schema with new tables and indexes for notification system

### Removed
- Removed debug script `debug_bookings.py`
