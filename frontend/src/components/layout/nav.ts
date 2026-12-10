import type { ComponentType, SVGProps } from "react";

import {
  ChartIcon,
  FlagIcon,
  HandshakeIcon,
  HomeIcon,
  InboxIcon,
  ListIcon,
  MegaphoneIcon,
  ReceiptIcon,
  ScanIcon,
  SettingsIcon,
  ShieldIcon,
  StoreIcon,
  UserIcon,
  WalletIcon,
} from "@/components/icons";
import type { Role } from "@/lib/types";

export type NavItem = {
  to: string;
  label: string;
  icon: ComponentType<SVGProps<SVGSVGElement> & { size?: number }>;
  end?: boolean;
};

/** Navigation per role. The first four items appear in the mobile bottom bar. */
export const NAV: Record<Role, NavItem[]> = {
  business_owner: [
    { to: "/app/dashboard", label: "Home", icon: HomeIcon },
    { to: "/app/campaigns", label: "Campaigns", icon: MegaphoneIcon },
    { to: "/app/deals", label: "Deals", icon: HandshakeIcon },
    { to: "/app/payments", label: "Payments", icon: WalletIcon },
    { to: "/app/invoices", label: "Invoices", icon: ReceiptIcon },
    { to: "/app/business", label: "Business", icon: StoreIcon },
    { to: "/redeem", label: "Redeem codes", icon: ScanIcon },
  ],
  influencer: [
    { to: "/app/dashboard", label: "Home", icon: HomeIcon },
    { to: "/app/deals", label: "Deals", icon: HandshakeIcon },
    { to: "/app/earnings", label: "Earnings", icon: WalletIcon },
    { to: "/app/profile", label: "Profile", icon: UserIcon },
  ],
  business_staff: [{ to: "/redeem", label: "Redeem", icon: ScanIcon }],
  admin: [
    { to: "/admin", label: "Overview", icon: ChartIcon, end: true },
    { to: "/admin/verification", label: "Verification", icon: ShieldIcon },
    { to: "/admin/flags", label: "Flags", icon: FlagIcon },
    { to: "/admin/businesses", label: "Businesses", icon: StoreIcon },
    { to: "/admin/campaigns", label: "Campaigns", icon: MegaphoneIcon },
    { to: "/admin/invoices", label: "Invoices", icon: ReceiptIcon },
    { to: "/admin/leads", label: "Leads", icon: InboxIcon },
    { to: "/admin/settings", label: "Settings", icon: SettingsIcon },
    { to: "/admin/audit", label: "Audit log", icon: ListIcon },
  ],
};

export const SECONDARY_NAV: NavItem[] = [
  { to: "/app/notifications", label: "Notifications", icon: InboxIcon },
  { to: "/app/account", label: "Account", icon: UserIcon },
];
