function matlab_filter_trace_from_mat(inputMatPath, minisRepoPath, outputMatPath)
addpath(fullfile(minisRepoPath, 'source_code'));

payload = load(inputMatPath);

filtering.state = 'on';
filtering.nSweeps = double(payload.nSweeps);
filtering.excludedTimes.startPulse = double(payload.startPulse);
filtering.excludedTimes.endPulse = double(payload.endPulse);
filtering.filtfs = {char(payload.filtfs)};

trace = double(payload.trace(:));
[filtered, spectrum] = filterMinis(trace, double(payload.dt), filtering, false, [], filtering.filtfs);

save(outputMatPath, 'filtered', 'spectrum', '-v7');
end
