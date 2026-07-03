import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import React from 'react';

const loginWithChannelMock = jest.fn().mockResolvedValue(undefined);
const navigateMock = jest.fn();

jest.mock('@/hooks/use-login-request', () => ({
  useLogin: () => ({ login: jest.fn(), loading: false }),
  useRegister: () => ({ register: jest.fn(), loading: false }),
  useLoginChannels: () => ({
    channels: [{ channel: 'dingtalk', display_name: 'DingTalk', icon: 'dingtalk' }],
    loading: false,
  }),
  useLoginWithChannel: () => ({
    login: loginWithChannelMock,
    loading: false,
  }),
}));

jest.mock('@/hooks/use-system-request', () => ({
  useSystemConfig: () => ({
    config: { disablePasswordLogin: true, registerEnabled: 0 },
    loading: false,
  }),
}));

jest.mock('@/hooks/auth-hooks', () => ({
  useAuth: () => ({ isLogin: false }),
}));

jest.mock('@/utils', () => ({
  rsaPsw: jest.fn((value: string) => value),
}));

jest.mock('react-router', () => ({
  useNavigate: () => navigateMock,
}));

jest.mock('@/components/spotlight', () => () => <div data-testid="spotlight" />);

jest.mock('./bg', () => ({
  BgSvg: () => <div data-testid="bg-svg" />,
}));

jest.mock('./card', () => {
  const React = require('react');
  return {
    __esModule: true,
    default: ({ children }: { children: React.ReactNode }) => <div data-testid="flip-card">{children}</div>,
    FlipFaceContext: React.createContext('front'),
  };
});

jest.mock('@/components/svg-icon', () => () => <span data-testid="svg-icon" />);

jest.mock('@/components/ui/button', () => {
  const React = require('react');
  const Button = ({ children, onClick, ...props }: any) => (
    <button onClick={onClick} {...props}>
      {children}
    </button>
  );
  return {
    Button,
    ButtonLoading: Button,
  };
});

jest.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

const Login = require('./index').default;


describe('login next page', () => {
  beforeEach(() => {
    loginWithChannelMock.mockClear();
    navigateMock.mockClear();
  });

  it('shows only the DingTalk SSO button when password login is disabled', async () => {
    render(<Login />);

    expect(screen.queryByTestId('auth-form')).not.toBeInTheDocument();
    expect(screen.queryByTestId('auth-email')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /sign in with dingtalk/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /sign in with dingtalk/i }));

    await waitFor(() => {
      expect(loginWithChannelMock).toHaveBeenCalledWith('dingtalk');
    });
    expect(navigateMock).not.toHaveBeenCalled();
  });
});
