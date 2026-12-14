import mongoose from "mongoose";
import { env } from "./env.js";

/**
 * Connect to MongoDB Atlas using the configured MONGODB_URI.
 * Never log the full connection string so credentials stay hidden.
 */
export const connectDB = async () => {
  try {
    const conn = await mongoose.connect(env.mongodbUri);
    console.log(`MongoDB connected: ${conn.connection.host}`);
  } catch (error) {
    console.error(`MongoDB connection error: ${error.message}`);
    process.exit(1);
  }
};
