% Helper function demonstrating multi-file .m workspace imports in GNU Octave WASM
function [u, xi, xd] = pid_step(err, xi, xd, dt, kp, ki, kd, N)
  d_term = (N / (1 + N * dt)) * (kd * err - xd);
  u = kp * err + xi + d_term;
  xi = xi + dt * ki * err;
  xd = xd + dt * d_term;
end
