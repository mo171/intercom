import { CheckIcon } from "lucide-react";
import Link from "next/link";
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
import { Reveal } from "./reveal";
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
          <Reveal key={plan.name} delay={i * 90}>
            <Card
              className={cn(
                "h-full rounded-3xl [--card-spacing:--spacing(6)] lg:[--card-spacing:--spacing(8)]",
                // The opposite theme's surface, so Pro stands out without a color.
                plan.featured &&
                  "bg-ink text-white ring-white/10 dark:bg-white dark:text-black",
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
                    "mt-auto rounded-full",
                    plan.featured &&
                      "border-transparent bg-white text-black hover:bg-white/90 hover:text-black dark:border-transparent dark:bg-black dark:text-white dark:hover:bg-black/85 dark:hover:text-white",
                  )}
                  nativeButton={false}
                  render={<Link href={routes.signUp} />}
                >
                  {plan.cta}
                </Button>
              </CardContent>
            </Card>
          </Reveal>
        ))}
      </div>
    </Section>
  );
}
