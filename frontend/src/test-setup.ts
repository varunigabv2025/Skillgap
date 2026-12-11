import '@testing-library/jest-dom/vitest';
import { cleanup, configure } from '@testing-library/react';
import { afterEach } from 'vitest';

afterEach(() => cleanup());

configure({
  getElementError(message, container) {
    const privateValues = Array.from(container.querySelectorAll<HTMLInputElement>(
      'input[type="password"], input[autocomplete="new-password"]',
    )).map((input) => input.value).filter(Boolean);
    const sanitized = privateValues.reduce<string>(
      (result, value) => result.replaceAll(value, '[redacted]'), message ?? '',
    );
    return new Error(sanitized);
  },
});
