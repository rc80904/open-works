import React from "react";
import {createRoot} from "react-dom/client";
import Scorebook from "./app/scorebook";
import "./app/globals.css";
createRoot(document.getElementById("root")!).render(<Scorebook/>);
