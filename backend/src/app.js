import cors from "cors";
import express from "express";
import rateLimit from "express-rate-limit";
import helmet from "helmet";
import mongoose from "mongoose";
import morgan from "morgan";

import { env } from "./config/env.js";
import { errorHandler } from "./middleware/errorHandler.js";
import { notFound } from "./middleware/notFound.js";
import authRoutes from "./routes/authRoutes.js";
import brandRoutes from "./routes/brandRoutes.js";
import campaignRoutes from "./routes/campaignRoutes.js";
import postRoutes from "./routes/postRoutes.js";

const app = express();

// Security HTTP headers
app.use(helmet());

// Restrict cross-origin requests to configured frontend origin
app.use(
  cors({
    origin: env.corsOrigin,
    credentials: true,
  })
);

// Parse JSON request bodies
app.use(express.json({ limit: "1mb" }));

// Request logging in development only
if (env.nodeEnv === "development") {
  app.use(morgan("dev"));
}

// General API rate limit
const apiLimiter = rateLimit({
  windowMs: 15 * 60 * 1000,
  max: 100,
  standardHeaders: true,
  legacyHeaders: false,
  message: {
    success: false,
    message: "Too many requests, please try again later.",
  },
});
app.use("/api", apiLimiter);

// Stricter rate limit on authentication endpoints to mitigate brute-force attempts
const authLimiter = rateLimit({
  windowMs: 15 * 60 * 1000,
  max: 20,
  standardHeaders: true,
  legacyHeaders: false,
  message: {
    success: false,
    message: "Too many authentication attempts, please try again later.",
  },
});

// Routes
app.use("/api/auth", authLimiter, authRoutes);
app.use("/api/brands", brandRoutes);
app.use("/api/campaigns", campaignRoutes);
app.use("/api/posts", postRoutes);

// Health check route
app.get("/api/health", (_req, res) => {
  const dbStates = {
    0: "disconnected",
    1: "connected",
    2: "connecting",
    3: "disconnecting",
  };

  res.status(200).json({
    success: true,
    message: "BrandForge AI backend is healthy",
    data: {
      status: "ok",
      database: dbStates[mongoose.connection.readyState] || "unknown",
      timestamp: new Date().toISOString(),
    },
  });
});

// 404 & central error handling
app.use(notFound);
app.use(errorHandler);

export default app;
