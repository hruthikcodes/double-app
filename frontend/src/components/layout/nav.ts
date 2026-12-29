import type { ComponentType, SVGProps } from "react";

import {
  ChartIcon,
  FlagIcon,
  HandshakeIcon,
  HomeIcon,
  InboxIcon,
  ListIcon,
  MegaphoneIcon,
  QueueIcon,
  ReceiptIcon,
  RocketIcon,
  ScanIcon,
  SettingsIcon,
  ShieldIcon,
  StoreIcon,
  TagIcon,
  UserIcon,
  WalletIcon,
} from "@/components/icons";
import { isBrandCategory, type Me, type Role } from "@/lib/types";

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
    { to: "/app/launch", label: "Launch", icon: RocketIcon },
    { to: "/app/deals", label: "Deals", icon: HandshakeIcon },
    { to: "/app/payments", label: "Payments", icon: WalletIcon },
    { to: "/app/invoices", label: "Invoices", icon: ReceiptIcon },
    { to: "/app/business", label: "Business", icon: StoreIcon },
    { to: "/redeem", label: "Redeem codes", icon: ScanIcon },
  ],
  influencer: [
    { to: "/app/dashboard", label: "Home", icon: HomeIcon },
    { to: "/app/offers", label: "Offers", icon: TagIcon },
    { to: "/app/deals", label: "Deals", icon: HandshakeIcon },
    { to: "/app/earnings", label: "Earnings", icon: WalletIcon },
    { to: "/app/profile", label: "Profile", icon: UserIcon },
  ],
  business_staff: [{ to: "/redeem", label: "Redeem", icon: ScanIcon }],
  admin: [
    { to: "/admin", label: "Overview", icon: ChartIcon, end: true },
    { to: "/admin/launch-queue", label: "Queue", icon: QueueIcon },
    { to: "/admin/verification", label: "Verification", icon: ShieldIcon },
    { to: "/admin/flags", label: "Flags", icon: FlagIcon },
    { to: "/admin/launch", label: "Launch campaigns", icon: RocketIcon },
    { to: "/admin/businesses", label: "Businesses", icon: StoreIcon },
    { to: "/admin/campaigns", label: "Campaigns", icon: MegaphoneIcon },
    { to: "/admin/invoices", label: "Invoices", icon: ReceiptIcon },
    { to: "/admin/leads", label: "Leads", icon: InboxIcon },
    { to: "/admin/settings", label: "Settings", icon: SettingsIcon },
    { to: "/admin/audit", label: "Audit log", icon: ListIcon },
  ],
};

/** Brands and agencies only run Launch Campaigns, so the local-business pages are hidden for them. */
const BRAND_NAV: NavItem[] = [
  { to: "/app/dashboard", label: "Home", icon: HomeIcon },
  { to: "/app/launch", label: "Launch", icon: RocketIcon },
  { to: "/app/invoices", label: "Invoices", icon: ReceiptIcon },
  { to: "/app/business", label: "Business", icon: StoreIcon },
];

export function navFor(me: Me): NavItem[] {
  if (me.user.role === "business_owner" && isBrandCategory(me.business?.category)) return BRAND_NAV;
  // Meme designers don't take local promotion deals.
  if (me.influencer?.account_type === "designer") return NAV.influencer.filter((item) => item.to !== "/app/deals");
  return NAV[me.user.role];
}

export const SECONDARY_NAV: NavItem[] = [
  { to: "/app/notifications", label: "Notifications", icon: InboxIcon },
  { to: "/app/account", label: "Account", icon: UserIcon },
];
