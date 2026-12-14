import app from "./app.js";
import { connectDB } from "./config/db.js";
import { env } from "./config/env.js";

const startServer = async () => {
  await connectDB();

  app.listen(env.port, () => {
    console.log(
      `BrandForge AI backend running in ${env.nodeEnv} mode on port ${env.port}`
    );
  });
};

startServer();
