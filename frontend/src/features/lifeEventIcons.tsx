import {
  Accessibility, Baby, Briefcase, BriefcaseBusiness, GraduationCap, Heart, HeartHandshake, Sparkles, Sprout, UserRound,
  type LucideIcon,
} from "lucide-react";

const ICONS: Record<string, LucideIcon> = {
  "graduation-cap": GraduationCap,
  baby: Baby,
  briefcase: Briefcase,
  sprout: Sprout,
  "user-round": UserRound,
  "heart-handshake": HeartHandshake,
  rings: Heart,
  accessibility: Accessibility,
  "briefcase-business": BriefcaseBusiness,
};

export const lifeEventIcon = (name: string): LucideIcon => ICONS[name] ?? Sparkles;
