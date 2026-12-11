import { describe, expect, it } from 'vitest';
import { safeResourceUrl } from './safe-resource-url';

describe('external resource URL handling', () => {
  it('keeps valid credential-free HTTPS resources', () => {
    expect(safeResourceUrl('https://example.org/course')).toBe('https://example.org/course');
  });

  it.each([undefined, null, 1, 'javascript:alert(1)', 'http://example.org', 'https://user:secret@example.org'])(
    'rejects non-HTTPS, malformed, and credential-bearing values (%s)', (value) => {
      expect(safeResourceUrl(value)).toBeNull();
    },
  );
});
