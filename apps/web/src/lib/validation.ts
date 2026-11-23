import { z } from "zod";

export const loginSchema = z.object({
  email: z.string().trim().email("Enter a valid email address").max(255),
  password: z.string().min(1, "Enter your password").max(128),
});

export const registerSchema = z.object({
  name: z.string().trim().min(2, "Enter your full name").max(100),
  organization: z.string().trim().min(2, "Enter your organisation name").max(150),
  email: z.string().trim().email("Enter a valid email address").max(255),
  phone: z.string().trim().regex(/^(?:\\+?254|0)?[17]\\d{8}$/, "Enter a valid Kenyan mobile number"),
  password: z.string().min(12, "Use at least 12 characters").max(128)
    .regex(/[A-Za-z]/, "Include at least one letter")
    .regex(/[0-9]/, "Include at least one number"),
});

export const applicantRegisterSchema = z.object({
  name: z.string().trim().min(2, "Enter your full name").max(180),
  email: z.string().trim().email("Enter a valid email address").max(255),
  password: z.string().min(12, "Use at least 12 characters").max(128)
    .regex(/[A-Za-z]/, "Include at least one letter")
    .regex(/[0-9]/, "Include at least one number"),
});

export const supportSchema = z.object({
  name: z.string().trim().min(2, "Enter your name").max(100),
  email: z.string().trim().email("Enter a valid email address").max(255),
  phone: z.string().trim().max(32).optional().or(z.literal("")),
  topic: z.string().min(1, "Choose a topic"),
  message: z.string().trim().min(20, "Tell us a bit more (at least 20 characters)").max(4000),
});
