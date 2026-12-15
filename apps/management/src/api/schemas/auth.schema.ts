import { z } from 'zod';

// Login Request
export const loginRequestSchema = z.object({
  email: z.string().email(),
  password: z.string().min(1),
});

// Login Response
// The backend returns snake_case fields (access_token, first_name, ...);
// keep accepting the older camelCase shape too and normalize to the
// camelCase Account/LoginResponse the rest of the app consumes.
const accountSchema = z
  .object({
    id: z.string(),
    email: z.union([z.string().email(), z.null()]).optional(),
    first_name: z.string().optional().nullable(),
    firstName: z.string().optional().nullable(),
    last_name: z.string().optional().nullable(),
    lastName: z.string().optional().nullable(),
    username: z.string().optional().nullable(),
    account_type: z.string().optional().nullable(),
    accountType: z.string().optional().nullable(),
    is_active: z.boolean().optional(),
    isActive: z.boolean().optional(),
    is_verified: z.boolean().optional(),
    isVerified: z.boolean().optional(),
    profile_image_url: z.string().optional().nullable(),
    profileImageUrl: z.string().optional().nullable(),
    is_member: z.boolean().optional(),
    isMember: z.boolean().optional(),
    membership_number: z.string().optional().nullable(),
    membershipNumber: z.string().optional().nullable(),
  })
  .transform((data) => ({
    id: data.id,
    email: data.email ?? '',
    firstName: data.firstName ?? data.first_name ?? '',
    lastName: data.lastName ?? data.last_name ?? '',
    username: data.username ?? '',
    accountType: data.accountType ?? data.account_type ?? '',
    isActive: data.isActive ?? data.is_active ?? false,
    isVerified: data.isVerified ?? data.is_verified ?? false,
    profileImageUrl: data.profileImageUrl ?? data.profile_image_url ?? null,
    isMember: data.isMember ?? data.is_member ?? false,
    membershipNumber:
      data.membershipNumber ?? data.membership_number ?? null,
  }));

export const loginResponseSchema = z.object({
  status_code: z.number(),
  message: z.string(),
  data: z
    .object({
      access_token: z.string().optional(),
      accessToken: z.string().optional(),
      refresh_token: z.string().optional(),
      refreshToken: z.string().optional(),
      token_type: z.string().optional(),
      tokenType: z.string().optional(),
      account: accountSchema.optional(),
    })
    .transform((data) => ({
      accessToken: data.accessToken ?? data.access_token ?? '',
      refreshToken: data.refreshToken ?? data.refresh_token ?? '',
      tokenType: data.tokenType ?? data.token_type ?? null,
      account: data.account,
    })),
});

// Refresh Token Request
export const refreshTokenRequestSchema = z.object({
  refresh_token: z.string(),
});

// Refresh Token Response
export const refreshTokenResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: z
    .object({
      accessToken: z.string().optional(),
      refreshToken: z.string().optional(),
    })
    .optional(),
  accessToken: z.string().optional(),
  refreshToken: z.string().optional(),
});

// Change Password Request
export const changePasswordRequestSchema = z.object({
  currentPassword: z.string().min(1),
  newPassword: z.string().min(1),
  confirmNewPassword: z.string().min(1),
});

// Change Password Response
export const changePasswordResponseSchema = z.object({
  message: z.string().optional(),
  success: z.boolean().optional(),
});

// Forgot Password Request
export const forgotPasswordRequestSchema = z.object({
  email: z.string().email(),
});

// Forgot Password Response
export const forgotPasswordResponseSchema = z.object({
  message: z.string().optional(),
  success: z.boolean().optional(),
});

// Reset Password Request
export const resetPasswordRequestSchema = z.object({
  email: z.string().email(),
  otp: z.string().min(1),
  newPassword: z.string().min(1),
  confirmNewPassword: z.string().min(1),
});

// Reset Password Response
export const resetPasswordResponseSchema = z.object({
  message: z.string().optional(),
  success: z.boolean().optional(),
});

// Send Verification Email Request
export const sendVerificationEmailRequestSchema = z.object({
  email: z.string().email(),
});

// Send Verification Email Response
export const sendVerificationEmailResponseSchema = z.object({
  message: z.string().optional(),
  success: z.boolean().optional(),
});

// Verify Email Request
export const verifyEmailRequestSchema = z.object({
  email: z.string().email(),
  otp: z.string().min(1),
});

// Verify Email Response
export const verifyEmailResponseSchema = z.object({
  message: z.string().optional(),
  success: z.boolean().optional(),
});

// Logout Response
export const logoutResponseSchema = z.object({
  message: z.string().optional(),
  success: z.boolean().optional(),
});

// Export types
export type LoginRequest = z.infer<typeof loginRequestSchema>;
export type LoginResponse = z.infer<typeof loginResponseSchema>;
export type AuthAccount = z.infer<typeof accountSchema>;
export type RefreshTokenRequest = z.infer<typeof refreshTokenRequestSchema>;
export type RefreshTokenResponse = z.infer<typeof refreshTokenResponseSchema>;
export type ChangePasswordRequest = z.infer<typeof changePasswordRequestSchema>;
export type ChangePasswordResponse = z.infer<typeof changePasswordResponseSchema>;
export type ForgotPasswordRequest = z.infer<typeof forgotPasswordRequestSchema>;
export type ForgotPasswordResponse = z.infer<typeof forgotPasswordResponseSchema>;
export type ResetPasswordRequest = z.infer<typeof resetPasswordRequestSchema>;
export type ResetPasswordResponse = z.infer<typeof resetPasswordResponseSchema>;
export type SendVerificationEmailRequest = z.infer<typeof sendVerificationEmailRequestSchema>;
export type SendVerificationEmailResponse = z.infer<typeof sendVerificationEmailResponseSchema>;
export type VerifyEmailRequest = z.infer<typeof verifyEmailRequestSchema>;
export type VerifyEmailResponse = z.infer<typeof verifyEmailResponseSchema>;
export type LogoutResponse = z.infer<typeof logoutResponseSchema>;

