import type { ComponentType, SVGProps } from "react";

import {
  ChartIcon,
  HandshakeIcon,
  HomeIcon,
  InboxIcon,
  MegaphoneIcon,
  ShieldIcon,
  StoreIcon,
  UserIcon,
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
    { to: "/app/business", label: "Business", icon: StoreIcon },
  ],
  influencer: [
    { to: "/app/dashboard", label: "Home", icon: HomeIcon },
    { to: "/app/deals", label: "Deals", icon: HandshakeIcon },
    { to: "/app/profile", label: "Profile", icon: UserIcon },
  ],
  business_staff: [{ to: "/app/dashboard", label: "Home", icon: HomeIcon }],
  admin: [
    { to: "/admin", label: "Overview", icon: ChartIcon, end: true },
    { to: "/admin/verification", label: "Verification", icon: ShieldIcon },
    { to: "/admin/businesses", label: "Businesses", icon: StoreIcon },
    { to: "/admin/campaigns", label: "Campaigns", icon: MegaphoneIcon },
  ],
};

export const SECONDARY_NAV: NavItem[] = [
  { to: "/app/notifications", label: "Notifications", icon: InboxIcon },
  { to: "/app/account", label: "Account", icon: UserIcon },
];
