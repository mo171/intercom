import { CheckIcon } from "lucide-react";
import Link from "next/link";
import { LinkPendingLabel } from "@/components/link-pending";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { routes } from "@/lib/routes";
import { cn } from "@/lib/utils";
import { sections } from "./content";
import { Section } from "./section";
import { pricing } from "./story-content";

export function Pricing() {
  return (
    <Section
      id={sections.pricing}
      headline={pricing.headline}
      subhead={pricing.subhead}
      horizon
    >
      <div className="grid gap-4 md:grid-cols-2 md:gap-6">
        {pricing.plans.map((plan, i) => (
          <Card
            data-reveal
            key={plan.name}
            className={cn(
              "h-full rounded-3xl transition-[translate,box-shadow] duration-300 ease-out-expo [--card-spacing:--spacing(6)] hover:-translate-y-1.5 hover:shadow-lift hover:ring-foreground/25 lg:[--card-spacing:--spacing(8)]",
              i > 0 && "[--late:90ms]",
              // The opposite theme's surface, so Pro stands out without a color.
              plan.featured &&
                "bg-ink text-white ring-white/10 hover:ring-white/25 dark:bg-white dark:text-black",
            )}
          >
            <CardHeader className="gap-2">
              <CardTitle className="text-lg font-semibold">
                <h3>{plan.name}</h3>
              </CardTitle>
              <CardDescription
                className={cn(
                  "text-[15px]",
                  plan.featured && "text-current opacity-75",
                )}
              >
                {plan.description}
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-1 flex-col gap-8">
              <p className="flex items-baseline gap-2">
                <span className="text-5xl font-semibold tracking-[-0.04em] tabular-nums">
                  {plan.price}
                </span>
                <span className="opacity-75">{plan.period}</span>
              </p>
              <ul className="flex flex-col gap-3 text-[15px]">
                {plan.features.map((feature) => (
                  <li key={feature} className="flex gap-3">
                    <CheckIcon
                      aria-hidden
                      className="mt-0.5 size-4 shrink-0 opacity-75"
                    />
                    {feature}
                  </li>
                ))}
              </ul>
              <Button
                size="field"
                variant="outline"
                className={cn(
                  "mt-auto rounded-full hover:-translate-y-px",
                  plan.featured &&
                    "border-transparent bg-white text-black hover:bg-white/90 hover:text-black dark:border-transparent dark:bg-black dark:text-white dark:hover:bg-black/85 dark:hover:text-white",
                )}
                nativeButton={false}
                render={<Link href={routes.signUp} />}
              >
                <LinkPendingLabel>{plan.cta}</LinkPendingLabel>
              </Button>
            </CardContent>
          </Card>
        ))}
      </div>
    </Section>
  );
}
