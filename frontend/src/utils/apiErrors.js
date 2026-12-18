export function formatApiError(err, fallback = "Something went wrong") {
  return {
    message: err.response?.data?.message || fallback,
    errors: err.response?.data?.errors || [],
  };
}

export function formatGenerateError(err) {
  const status = err.response?.status;
  const errors = err.response?.data?.errors || [];

  if (status === 409) {
    return {
      message: "Generation is already in progress or completed for this campaign.",
      errors,
    };
  }
  if (status === 502) {
    return {
      message: "The AI service encountered a problem generating posts. Please try again.",
      errors,
    };
  }
  if (status === 503) {
    return {
      message: "The AI service is currently unavailable. Please try again later.",
      errors,
    };
  }
  if (status === 504) {
    return {
      message: "Post generation timed out. Please try again.",
      errors,
    };
  }

  return formatApiError(err, "Failed to generate posts");
}
