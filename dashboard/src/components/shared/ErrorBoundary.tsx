import React from "react";

interface Props {
  children: React.ReactNode;
  fallbackTitle?: string;
}

interface State {
  hasError: boolean;
  errorMessage: string;
}

export class ErrorBoundary extends React.Component<Props, State> {
  constructor(props: Props) {
    super(props);
    this.state = { hasError: false, errorMessage: "" };
  }

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, errorMessage: error?.message ?? "Unexpected UI error" };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div
          className="eng-card"
          role="alert"
          style={{
            margin: 20,
            borderColor: "rgba(239, 68, 68, 0.5)",
            background: "rgba(239, 68, 68, 0.08)",
          }}
        >
          <div className="eng-card-header" style={{ color: "#fca5a5" }}>
            <span>{this.props.fallbackTitle ?? "Component Error"}</span>
            <button
              type="button"
              className="btn btn-xs"
              onClick={() => this.setState({ hasError: false, errorMessage: "" })}
            >
              Retry Render
            </button>
          </div>
          <p className="mono" style={{ margin: 0, fontSize: 12, color: "#fecaca" }}>
            {this.state.errorMessage}
          </p>
        </div>
      );
    }
    return this.props.children;
  }
}
