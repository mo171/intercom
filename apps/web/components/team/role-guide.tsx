import { CheckIcon } from "lucide-react";
import { SettingsSection } from "@/components/dashboard/settings-section";
import type { MemberRole } from "@movindesk/shared";
import { ROLE_LABELS } from "./role";

/** In step with the permissions of each role in Kinde (PRD 7.7). */
const GUIDE: readonly { role: MemberRole; can: readonly string[] }[] = [
  {
    role: "owner",
    can: [
      "Everything support can do",
      "Change the widget and the knowledge base",
      "Manage the team and billing",
    ],
  },
  {
    role: "support",
    can: ["Read and reply to conversations", "Use reply suggestions"],
  },
];

export function RoleGuide() {
  return (
    <SettingsSection title="What each role can do">
      {GUIDE.map(({ role, can }) => (
        <div key={role} className="flex flex-col gap-2.5 p-4">
          <h3 className="text-sm font-medium">{ROLE_LABELS[role]}</h3>
          <ul className="flex flex-col gap-1.5">
            {can.map((item) => (
              <li
                key={item}
                className="flex items-start gap-2 text-[13px]/snug text-muted-foreground"
              >
                <CheckIcon className="mt-px size-3.5 shrink-0" aria-hidden />
                {item}
              </li>
            ))}
          </ul>
        </div>
      ))}
    </SettingsSection>
  );
}
