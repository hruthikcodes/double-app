import type { ComponentType, SVGProps } from "react";

import {
  ActivityIcon,
  CalendarIcon,
  ChartIcon,
  HandshakeIcon,
  HomeIcon,
  InboxIcon,
  InvoiceIcon,
  MegaphoneIcon,
  PinIcon,
  QueueIcon,
  ReceiptIcon,
  RocketIcon,
  ScanIcon,
  ServerIcon,
  SettingsIcon,
  ShieldIcon,
  StoreIcon,
  TagIcon,
  TicketIcon,
  UserIcon,
  UsersIcon,
  WalletIcon,
} from "@/components/icons";
import { isBrandCategory, type Me } from "@/lib/types";

export type NavItem = {
  to: string;
  label: string;
  icon: ComponentType<SVGProps<SVGSVGElement> & { size?: number }>;
};
export type NavGroup = { label?: string; items: NavItem[] };

const OWNER: NavItem[] = [
  { to: "/app/dashboard", label: "Home", icon: HomeIcon },
  { to: "/app/campaigns", label: "Campaigns", icon: MegaphoneIcon },
  { to: "/app/launch", label: "Launch", icon: RocketIcon },
  { to: "/app/deals", label: "Deals", icon: HandshakeIcon },
  { to: "/app/payments", label: "Payments", icon: WalletIcon },
  { to: "/app/invoices", label: "Invoices", icon: InvoiceIcon },
  { to: "/app/business", label: "Business", icon: StoreIcon },
  { to: "/redeem", label: "Redeem codes", icon: ScanIcon },
];
/** Brands and agencies only run Launch Campaigns, so the local-business pages are hidden for them. */
const BRAND: NavItem[] = [
  { to: "/app/dashboard", label: "Home", icon: HomeIcon },
  { to: "/app/launch", label: "Launch", icon: RocketIcon },
  { to: "/app/invoices", label: "Invoices", icon: InvoiceIcon },
  { to: "/app/business", label: "Business", icon: StoreIcon },
];
const CREATOR: NavItem[] = [
  { to: "/app/dashboard", label: "Home", icon: HomeIcon },
  { to: "/app/offers", label: "Offers", icon: TagIcon },
  { to: "/app/deals", label: "Deals", icon: HandshakeIcon },
  { to: "/app/earnings", label: "Earnings", icon: WalletIcon },
  { to: "/app/profile", label: "Profile", icon: UserIcon },
];
const STAFF: NavItem[] = [{ to: "/redeem", label: "Redeem", icon: ScanIcon }];
const ADMIN: NavGroup[] = [
  {
    items: [
      { to: "/admin", label: "Overview", icon: HomeIcon },
      { to: "/admin/launch-queue", label: "Queue", icon: QueueIcon },
      { to: "/admin/users", label: "Accounts", icon: UsersIcon },
      { to: "/admin/activity", label: "Activity", icon: ActivityIcon },
      { to: "/admin/insights", label: "Insights", icon: ChartIcon },
    ],
  },
  {
    label: "People",
    items: [
      { to: "/admin/businesses", label: "Businesses", icon: StoreIcon },
      { to: "/admin/verification", label: "Creators", icon: ShieldIcon },
      { to: "/admin/leads", label: "Enquiries", icon: InboxIcon },
    ],
  },
  {
    label: "Local Promotions",
    items: [
      { to: "/admin/campaigns", label: "Campaigns", icon: MegaphoneIcon },
      { to: "/app/deals", label: "Deals", icon: HandshakeIcon },
      { to: "/admin/codes", label: "Codes", icon: TicketIcon },
      { to: "/admin/bills", label: "Bills", icon: ReceiptIcon },
      { to: "/redeem", label: "Redeem codes", icon: ScanIcon },
    ],
  },
  {
    label: "Launch Campaigns",
    items: [
      { to: "/admin/launch", label: "Launch campaigns", icon: RocketIcon },
      { to: "/admin/launch/bookings", label: "Bookings", icon: CalendarIcon },
    ],
  },
  {
    label: "Money",
    items: [
      { to: "/admin/money", label: "Payments", icon: WalletIcon },
      { to: "/admin/invoices", label: "Invoices", icon: InvoiceIcon },
    ],
  },
  {
    label: "Platform",
    items: [
      { to: "/admin/places", label: "Cities and areas", icon: PinIcon },
      { to: "/admin/system", label: "System", icon: ServerIcon },
      { to: "/admin/settings", label: "Settings", icon: SettingsIcon },
    ],
  },
];

/** The menu for whoever is logged in. The first four pages are also in the phone's bottom bar. */
export function navFor(me: Me): NavGroup[] {
  switch (me.user.role) {
    case "admin":
      return ADMIN;
    case "business_staff":
      return [{ items: STAFF }];
    case "business_owner":
      return [{ items: isBrandCategory(me.business?.category) ? BRAND : OWNER }];
    case "influencer":
      // Meme designers don't take local promotion deals.
      return [{ items: me.influencer?.account_type === "designer" ? CREATOR.filter((i) => i.to !== "/app/deals") : CREATOR }];
  }
}

export const SECONDARY_NAV: NavItem[] = [
  { to: "/app/notifications", label: "Notifications", icon: InboxIcon },
  { to: "/app/account", label: "Account", icon: UserIcon },
];

/** The menu item this page belongs to: the longest address the page's own one starts with. */
export function currentItem(items: NavItem[], pathname: string): NavItem | undefined {
  return items
    .filter((i) => pathname === i.to || pathname.startsWith(`${i.to}/`))
    .sort((a, b) => b.to.length - a.to.length)[0];
}
