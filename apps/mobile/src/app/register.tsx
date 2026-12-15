import New from "../features/auth/register";
import Legacy from "../features/auth-legacy/register";
import { flagSwitch } from "../components/flag-switch";

/** Redesigned screen behind the "new_auth_screens" feature flag. */
export default flagSwitch("new_auth_screens", New, Legacy);
