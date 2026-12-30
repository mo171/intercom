import type { WidgetSettings, WidgetSettingsInput } from "@movindesk/shared";
import type { UseFormReturn } from "react-hook-form";

export type WidgetSettingsForm = UseFormReturn<
  WidgetSettingsInput,
  unknown,
  WidgetSettings
>;
