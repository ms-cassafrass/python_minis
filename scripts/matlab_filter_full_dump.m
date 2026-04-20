function matlab_filter_full_dump(abfPath, minisRepoPath, outputMatPath)
addpath(fullfile(minisRepoPath, 'source_code'));

dataProperties = loadABF(abfPath);
dt = dataProperties.dt;
numSweeps = dataProperties.hd.lActualEpisodes;

filtering.state = 'on';
filtering.nSweeps = numSweeps;
filtering.excludedTimes.startPulse = [];
filtering.excludedTimes.endPulse = [];
filtering.filtfs = {'50, 150'};

trace = dataProperties.sweep;
[filtered, ~] = filterMinis(trace, dt, filtering, false);

save(outputMatPath, 'filtered', 'dt', '-v7');
end
