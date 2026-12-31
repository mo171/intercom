import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { sections } from "./content";
import { Reveal } from "./reveal";
import { Section } from "./section";
import { questions } from "./story-content";

export function Questions() {
  return (
    <Section
      id={sections.questions}
      headline={questions.headline}
      className="lg:grid lg:grid-cols-[1fr_1.6fr] lg:items-start"
    >
      <Reveal delay={80}>
        <Accordion defaultValue={[questions.items[0]?.question]}>
          {questions.items.map((item) => (
            <AccordionItem key={item.question} value={item.question}>
              <AccordionTrigger className="gap-4 py-5 text-base hover:no-underline md:text-lg">
                {item.question}
              </AccordionTrigger>
              <AccordionContent className="max-w-[60ch] pb-6 text-[15px]/relaxed text-muted-foreground md:text-base/relaxed">
                {item.answer}
              </AccordionContent>
            </AccordionItem>
          ))}
        </Accordion>
      </Reveal>
    </Section>
  );
}
