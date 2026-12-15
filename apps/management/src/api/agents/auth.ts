import { z } from "zod";

import { apiClient, clearTokens, setAccount, clearAccount, notifyAccountSessionChanged } from '../client';
import { getAccountProfile } from './accounts';
import { mergeAccountDetails } from '@/lib/account';
import {
  loginRequestSchema,
  loginResponseSchema,
  changePasswordRequestSchema,
  changePasswordResponseSchema,
  forgotPasswordRequestSchema,
  forgotPasswordResponseSchema,
  resetPasswordRequestSchema,
  resetPasswordResponseSchema,
  sendVerificationEmailRequestSchema,
  sendVerificationEmailResponseSchema,
  verifyEmailRequestSchema,
  verifyEmailResponseSchema,
  logoutResponseSchema,
  type LoginRequest,
  type AuthAccount,
  type ChangePasswordRequest,
  type ChangePasswordResponse,
  type ForgotPasswordRequest,
  type ForgotPasswordResponse,
  type ResetPasswordRequest,
  type ResetPasswordResponse,
  type SendVerificationEmailRequest,
  type SendVerificationEmailResponse,
  type VerifyEmailRequest,
  type VerifyEmailResponse,
  type LogoutResponse,
} from '../schemas/auth.schema';

const challengeSchema = z.object({
  data: z.object({
    challenge_id: z.string().uuid(),
    email_hint: z.string(),
    expires_in: z.number().positive(),
    delivery: z.literal("local").optional(),
  }),
});

export type SignInChallenge = z.infer<typeof challengeSchema>["data"];

function checkAuthResponse(raw: { status_code?: number; message?: string }) {
  if (raw.status_code !== undefined && raw.status_code >= 400) {
    throw new Error(raw.message || "Couldn’t sign in.");
  }
}

export async function startSignIn(data: LoginRequest): Promise<SignInChallenge> {
  const credentials = loginRequestSchema.parse(data);
  const response = await apiClient.post("/auth/login/", { ...credentials, platform_type: "web" });
  checkAuthResponse(response.data);
  return challengeSchema.parse(response.data).data;
}

export async function completeSignIn(challengeId: string, code: string): Promise<AuthAccount> {
  const response = await apiClient.post("/auth/login/verify/", { challenge_id: challengeId, code });
  checkAuthResponse(response.data);
  const { data: payload } = loginResponseSchema.parse(response.data);
  if (!payload.account) throw new Error("No account was returned. Sign in again.");

  notifyAccountSessionChanged();
  let account = payload.account;
  try {
    account = mergeAccountDetails(payload.account, (await getAccountProfile()).data) ?? account;
  } catch {
    // The verified session already includes the account.
  }
  setAccount(account);
  return account;
}

/**
 * Logout - ends the session (the API clears its cookie)
 */
export const logout = async (): Promise<LogoutResponse> => {
  try {
    const response = await apiClient.post<LogoutResponse>('/auth/logout');
    const validatedResponse = logoutResponseSchema.parse(response.data);
    return validatedResponse;
  } finally {
    clearTokens();
    clearAccount();
  }
};

/**
 * Change password
 */
export const changePassword = async (data: ChangePasswordRequest): Promise<ChangePasswordResponse> => {
  const validatedData = changePasswordRequestSchema.parse(data);
  const response = await apiClient.post<ChangePasswordResponse>('/auth/change-password', validatedData);
  return changePasswordResponseSchema.parse(response.data);
};

/**
 * Forgot password - send OTP to email
 */
export const forgotPassword = async (data: ForgotPasswordRequest): Promise<ForgotPasswordResponse> => {
  const validatedData = forgotPasswordRequestSchema.parse(data);
  const response = await apiClient.post<ForgotPasswordResponse>('/auth/forgot-password', validatedData);
  return forgotPasswordResponseSchema.parse(response.data);
};

/**
 * Reset password with OTP
 */
export const resetPassword = async (data: ResetPasswordRequest): Promise<ResetPasswordResponse> => {
  const validatedData = resetPasswordRequestSchema.parse(data);
  const response = await apiClient.post<ResetPasswordResponse>('/auth/reset-password', validatedData);
  return resetPasswordResponseSchema.parse(response.data);
};

/**
 * Send verification email
 */
export const sendVerificationEmail = async (data: SendVerificationEmailRequest): Promise<SendVerificationEmailResponse> => {
  const validatedData = sendVerificationEmailRequestSchema.parse(data);
  const response = await apiClient.post<SendVerificationEmailResponse>('/auth/send-verification-email', validatedData);
  return sendVerificationEmailResponseSchema.parse(response.data);
};

/**
 * Verify email with OTP
 */
export const verifyEmail = async (data: VerifyEmailRequest): Promise<VerifyEmailResponse> => {
  const validatedData = verifyEmailRequestSchema.parse(data);
  const response = await apiClient.post<VerifyEmailResponse>('/auth/verify-email', validatedData);
  return verifyEmailResponseSchema.parse(response.data);
};

