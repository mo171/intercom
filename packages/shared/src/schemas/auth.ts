import * as z from "zod";
import { emailSchema } from "./team";

/** What our sign-in and sign-up forms collect. Kinde emails and checks the code. */
export const authEmailSchema = z.object({ email: emailSchema });
export type AuthEmailInput = z.infer<typeof authEmailSchema>;
