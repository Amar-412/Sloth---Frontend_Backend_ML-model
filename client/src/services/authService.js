import { loginUserAPI, registerUserAPI } from './apiClient';

const logAuth = (...args) => {
  console.log('[auth]', ...args);
};

export function isValidEmail(email) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim());
}

/**
 * @returns {{ success: boolean, user?: object, error?: string }}
 */
export async function registerUser({ name, email, password, confirmPassword }) {
  const trimmedName = name?.trim();
  const trimmedEmail = email?.trim().toLowerCase();

  if (!trimmedName) return { success: false, error: 'Name is required.' };
  if (!trimmedEmail) return { success: false, error: 'Email is required.' };
  if (!isValidEmail(trimmedEmail)) return { success: false, error: 'Enter a valid email address.' };
  if (!password) return { success: false, error: 'Password is required.' };
  if (password.length < 6) return { success: false, error: 'Password must be at least 6 characters.' };
  if (password !== confirmPassword) return { success: false, error: 'Passwords do not match.' };

  try {
    console.log('Calling backend /auth/register');
    logAuth('register request', {
      name: trimmedName,
      email: trimmedEmail,
      password: '[redacted]',
      passwordLength: password.length,
    });
    const response = await registerUserAPI(trimmedName, trimmedEmail, password);
    console.log('Register response:', response);
    logAuth('register response', response);
    if (response?.success) {
      return response;
    }

    return { success: false, error: response?.error || 'Registration failed.' };
  } catch (error) {
    logAuth('register error', error);
    return { success: false, error: error.message || 'Registration failed.' };
  }
}

/**
 * @returns {{ success: boolean, user?: object, error?: string }}
 */
export async function loginUser(email, password) {
  const trimmedEmail = email?.trim().toLowerCase();

  if (!trimmedEmail) return { success: false, error: 'Email is required.' };
  if (!password) return { success: false, error: 'Password is required.' };
  if (!isValidEmail(trimmedEmail)) return { success: false, error: 'Enter a valid email address.' };

  try {
    console.log('Calling backend /auth/login');
    logAuth('login request', {
      email: trimmedEmail,
      password: '[redacted]',
      passwordLength: password.length,
    });
    const response = await loginUserAPI(trimmedEmail, password);
    console.log('Login response:', response);
    logAuth('login response', response);
    if (response?.success) {
      return response;
    }

    return { success: false, error: response?.error || 'Login failed.' };
  } catch (error) {
    logAuth('login error', error);
    return { success: false, error: error.message || 'Login failed.' };
  }
}

export function logoutUser() {
  logAuth('logout');
}
