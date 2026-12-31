import { createHash, createHmac, timingSafeEqual } from "node:crypto";

export const SESSION_COOKIE_NAME = "att_session";
const SESSION_TTL_SECONDS = 8 * 60 * 60;

function sessionSecret(): string | null {
  const secret = process.env.APP_SESSION_SECRET;
  return secret && secret.length >= 32 ? secret : null;
}

function signature(expiresAt: string, secret: string): string {
  return createHmac("sha256", secret).update(expiresAt).digest("hex");
}

export function issueDashboardSession(): string {
  const secret = sessionSecret();
  if (!secret) throw new Error("APP_SESSION_SECRET must contain at least 32 characters");
  const expiresAt = String(Math.floor(Date.now() / 1000) + SESSION_TTL_SECONDS);
  return `${expiresAt}.${signature(expiresAt, secret)}`;
}

export function hasValidDashboardSession(value: string | undefined): boolean {
  const secret = sessionSecret();
  if (!secret || !value) return false;
  const [expiresAt, suppliedSignature, extra] = value.split(".");
  if (!expiresAt || !suppliedSignature || extra !== undefined || !/^\d+$/.test(expiresAt)) {
    return false;
  }
  const expires = Number(expiresAt);
  const now = Math.floor(Date.now() / 1000);
  if (!Number.isSafeInteger(expires) || expires <= now || expires > now + SESSION_TTL_SECONDS + 60) {
    return false;
  }
  const expected = signature(expiresAt, secret);
  const supplied = Buffer.from(suppliedSignature, "hex");
  const expectedBuffer = Buffer.from(expected, "hex");
  return supplied.length === expectedBuffer.length && timingSafeEqual(supplied, expectedBuffer);
}

export function verifyDashboardPassword(password: string): boolean {
  const expected = process.env.DASHBOARD_ACCESS_PASSWORD;
  if (!expected) return false;
  const actualHash = createHash("sha256").update(password).digest();
  const expectedHash = createHash("sha256").update(expected).digest();
  return timingSafeEqual(actualHash, expectedHash);
}
