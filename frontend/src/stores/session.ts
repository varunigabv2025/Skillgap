import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import type { Profile } from '../types/api';

interface SessionState {
  profile: Profile | null;
  token: string | null;
  theme: 'light' | 'dark';
  targetCareer: string;
  setSession: (profile: Profile, token: string) => void;
  clearSession: () => void;
  toggleTheme: () => void;
  setTargetCareer: (career: string) => void;
}

export const useSession = create<SessionState>()(persist((set) => ({
  profile: null,
  token: null,
  theme: 'light',
  targetCareer: '',
  setSession: (profile, token) => set({ profile, token }),
  clearSession: () => set({ profile: null, token: null, targetCareer: '' }),
  toggleTheme: () => set((state) => ({ theme: state.theme === 'light' ? 'dark' : 'light' })),
  setTargetCareer: (targetCareer) => set({ targetCareer }),
}), {
  name: 'skillgap-preferences',
  partialize: (state) => ({ theme: state.theme }) as SessionState,
}));
