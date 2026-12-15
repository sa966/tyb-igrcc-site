# Changelog

## [2026-05-07 09:42:57]

### Added
- Added Redis host kernel tuning command `make redis-host-tune` to optimize system settings for Redis performance
- Added health checks for database and Redis services in docker-compose to ensure services are fully ready before application starts

### Changed
- Modified account profile update endpoints to allow staff (in addition to admins) to update other users' profiles
- Changed handicap field updates to be admin-only while allowing other profile updates to succeed for non-admins
- Improved Redis connection handling in cache and pub/sub services with retry logic (5 attempts with 1 second delay)
- Enhanced Redis pub/sub listener with automatic reconnection and better error handling
- Refactored round creation process to queue guest invitations and participant notifications outside the main transaction for better reliability

### Fixed
- Fixed potential race conditions in Redis connection establishment
- Fixed Redis pub/sub listener to handle connection drops and automatically reconnect
- Fixed notification delivery for round invitations to ensure all invited participants receive notifications
- Fixed guest invitation processing to handle failures gracefully without blocking round creation

### Removed
- Removed trailing whitespace from docker-compose.yaml and makefile
- Removed trailing whitespace from various Python service files
