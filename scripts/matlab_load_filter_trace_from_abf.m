function matlab_load_filter_trace_from_abf(abfPath, minisRepoPath, outputMatPath, filtfs)
if nargin < 4 || isempty(filtfs)
    filtfs = '50, 150';
end

addpath(fullfile(minisRepoPath, 'source_code'));

dataProperties = loadABF(abfPath);
dt = dataProperties.dt;
numSweeps = dataProperties.hd.lActualEpisodes;

filtering.state = 'on';
filtering.nSweeps = numSweeps;
filtering.excludedTimes.startPulse = [];
filtering.excludedTimes.endPulse = [];
filtering.filtfs = {char(filtfs)};

trace = dataProperties.sweep;
[filtered, spectrum] = filterMinis(trace, dt, filtering, false, [], filtering.filtfs);

save(outputMatPath, 'trace', 'filtered', 'spectrum', 'dt', 'numSweeps', '-v7');
end
